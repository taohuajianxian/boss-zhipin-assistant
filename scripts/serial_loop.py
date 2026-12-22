#!/usr/bin/env python3





































import os
import sys



_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import json

try:
    from scripts.atomic_io import (
        atomic_dump_json, atomic_write_text, atomic_load_json,
    )
except ImportError:
    from atomic_io import atomic_dump_json, atomic_write_text, atomic_load_json

import os
import sys
import time
import argparse
import atexit

import subprocess

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SKILL_DIR)

from scripts.profile_loader import WORK_DIR, CITY_CODE as _PROFILE_CITY
from scripts.profile_loader import WORK_DIR_SOURCE, selfcheck_configs
from scripts import run_lock
from scripts import entitlement as ent
from scripts import cloud_client as cc
from scripts import job_filter
from scripts import stats_core
from scripts import decision_schema


JD_TO_READ = os.path.join(WORK_DIR, "jd_to_read.json")


MAX_READ_BATCH = 5
DECISION_FILE = os.path.join(WORK_DIR, "decision.json")

DECISION_DIR = os.path.join(WORK_DIR, "decisions")


def _decision_path(index):

    return os.path.join(DECISION_DIR, "decision_{0}.json".format(index))



_DECISION_VALID_VALUES = ('APPROVE', 'REJECT', 'NEED_JD')

_DECISION_DUMP_ERRORS = {'count': 0, 'last': ''}

_DECIDE_FAILURE = {'code': 0, 'kind': ''}


def _decide_mark_failed(kind, code=3):

    _DECIDE_FAILURE['kind'] = str(kind)
    _DECIDE_FAILURE['code'] = int(code or 3)


def _decide_reset_failure():
    _DECIDE_FAILURE['kind'] = ''
    _DECIDE_FAILURE['code'] = 0


def _decide_exit_code():

    return int(_DECIDE_FAILURE.get('code') or 0)


def _assert_decision_payload(index, data):









    if data is None or not isinstance(data, dict):
        raise ValueError(
            "[决策] ✗ 决策载荷非法: 期望 dict 且非 None, 实际 {0}".format(type(data).__name__))
    if not data:
        raise ValueError("[决策] ✗ 决策载荷为空 dict，拒绝落盘")
    _dec = str(data.get('decision') or '').strip().upper()
    if _dec not in _DECISION_VALID_VALUES:
        raise ValueError(
            "[决策] ✗ decision 取值非法: {0!r}，合法取值 {1}".format(
                data.get('decision'), list(_DECISION_VALID_VALUES)))
    _jid = str(data.get('jobId') or data.get('job_id') or '').strip()
    if not _jid:
        raise ValueError(
            "[决策] ✗ 第 {0} 条决策缺少 jobId，拒绝落盘"
            "（无岗位标识时 decide 无法回指岗位，会误投上一条）".format(index))


def _dump_decision(index, data):

    if isinstance(index, int) and index > 0:
        _assert_decision_payload(index, data)
        try:
            os.makedirs(DECISION_DIR, exist_ok=True)
            atomic_dump_json(_decision_path(index), data, indent=2)
        except Exception as e:
            _DECISION_DUMP_ERRORS['count'] += 1
            _DECISION_DUMP_ERRORS['last'] = str(e)
            print(f"[决策] ⚠ 决策落盘失败 decisions/decision_{index}.json: {e}"
                  f"（累计失败 {_DECISION_DUMP_ERRORS['count']} 次）")
            print("[决策] ★ 该条决策未落盘，decide 可能读不到本条决策；"
                  "请检查磁盘空间/目录权限后重写决策，勿直接投递")
    atomic_dump_json(DECISION_FILE, data, indent=2)


def _dump_decision_checked(index, data, context='决策落盘'):





    try:
        _dump_decision(index, data)
        return True
    except ValueError as _e:
        _DECISION_DUMP_ERRORS['count'] += 1
        _DECISION_DUMP_ERRORS['last'] = str(_e)
        print(f"[决策] ✗ {context}被拒: {_e}")
        print("[决策] ★ 处置: 先运行 --step next-batch 加载岗位并 --step read 生成 current_jd_<N>.json，"
              "使该条决策能回指具体岗位后重新写入，切勿直接投递")
        return False


LAST_DECISION_FILE = os.path.join(WORK_DIR, "decision_last.json")
SERIAL_PROGRESS = os.path.join(WORK_DIR, "serial_progress.json")
SURFACE_CACHE = os.path.join(WORK_DIR, "surface_cache.json")
PROGRESS_FILE = os.path.join(WORK_DIR, "stream_progress.json")
PAGE_WINDOW = os.path.join(WORK_DIR, "page_window.json")
PAGE_PROBE = os.path.join(WORK_DIR, "page_probe.json")


PROBE_TOP_FRESH = 600
PROBE_FRESH_RATIO = 0.05
PROBE_READY_RATIO = 0.85

PROBE_DEEP_RATIO = 0.50
PROBE_READY_TOP = 1500
PROBE_OVERLAP_OK = 0.70
PROBE_OVERLAP_MOVED = 0.30


RECENT_RESULTS = os.path.join(WORK_DIR, "recent_results.json")
RECENT_RESULTS_KEEP = 20

from scripts.webbridge_client import (
    SESSION, evaluate, health_check, ensure_active_tab,
    ensure_active_tab_ex, get_target_tab, set_target_tab, current_url,
    same_page,
    handle_popup, popup_residue,
    ProgressManager,
    is_terminal_fail_text,
    TERMINAL_FAIL_PATTERNS as _TERMINAL_FAIL_PATTERNS,
    TRANSIENT_FAIL_HINTS as _TRANSIENT_FAIL_HINTS,
)
from scripts.jd_reader import read_jd_for_job
from scripts.deliver_engine import (deliver_inplace, check_delivery_target, DAILY_TARGET,
                                    MAX_CONSECUTIVE_UNKNOWN, MAX_CONSECUTIVE_COMM,
                                    MAX_CONSECUTIVE_SELECTOR, PROFILE_MISMATCH_HINT,
                                    chat_block_state, dismiss_chat_block,
                                    finalize_delivery_status)
from scripts.recommend_loader import (
    navigate_to_recommend, scroll_next_batch, is_exhausted, get_state, reset_state,
    MAX_TOTAL_SCROLLS, STABLE_THRESHOLD,
    SCROLL_BUDGET_STEP, SCROLL_BUDGET_MAX_EXTRA,
)
from scripts.recommend_loader import clear_exhausted
from scripts.recommend_loader import RECOMMEND_POOL_TARGET
from scripts.keyword_evolver import (
    evaluate_page_results, get_next_keyword, add_evolved_keyword,
    mark_keyword_tried, navigate_to_search, start_new_page,
    load_page_state, save_page_state, reset_page_state,
    recommend_pool_gate,
)
from scripts.report_builder import build_report

from scripts.stop_codes import (
    describe as stop_describe,
    hint_of as stop_hint,
    is_manual as stop_is_manual,
    new_stop_record,
    STOP_CODES,
)






def _safe_clear(path):

    atomic_write_text(path, 'null')


def _archive_decision():




    try:
        if not os.path.exists(DECISION_FILE):
            return
        with open(DECISION_FILE, 'r', encoding='utf-8-sig') as f:
            raw = f.read().strip()
        if not raw or raw == 'null':
            return
        data = json.loads(raw)
        if isinstance(data, dict) and data:
            atomic_dump_json(LAST_DECISION_FILE, data, indent=2)
    except Exception:
        pass


def _clear_decision_file(index=None):





    _archive_decision()
    if os.path.exists(DECISION_FILE):
        _safe_clear(DECISION_FILE)
    if isinstance(index, int) and index > 0:
        _p = _decision_path(index)
        if os.path.exists(_p):



            try:
                os.unlink(_p)
            except OSError:
                _safe_clear(_p)


def _prefer_full_company(surface_company, jd_data):





    name = str(surface_company or '').strip()
    detail = ''
    if isinstance(jd_data, dict):
        detail = str(jd_data.get('company') or '').strip()
        if not detail:



            _bt = str(jd_data.get('boss_title') or '').strip()
            if '·' in _bt:
                detail = _bt.split('·')[0].strip()
    if not detail or detail == name:
        return name
    truncated = name.endswith(('...', '…')) or (detail.startswith(name) and len(detail) > len(name))
    return detail if (truncated or len(detail) > len(name)) else name


def resolve_audit_job_id(decision_data, cur_jd):









    if not isinstance(decision_data, dict):
        decision_data = {}
    if not isinstance(cur_jd, dict):
        cur_jd = {}
    return str(decision_data.get('jobId', '') or '') or str(cur_jd.get('jobId', '') or '')


def apply_profile_mismatch(progress, detail, hint=PROFILE_MISMATCH_HINT):













    progress['profile_mismatch_count'] = (progress.get('profile_mismatch_count') or 0) + 1
    count = progress['profile_mismatch_count']
    print(f"[串行] 跳过(画像不适配): 累计 {count} 条 - {detail}")

    hinted = False
    if count >= hint and not progress.get('profile_mismatch_hinted'):
        progress['profile_mismatch_hinted'] = True
        hinted = True
        print(f"[串行] ★ 已有 {count} 条岗位被平台判定画像不适配，"
              f"建议调整搜索关键词或岗位画像（改 user_profile.json 后重跑）")

    progress['consecutive_unknown_count'] = 0
    progress['consecutive_selector_count'] = 0
    return {"count": count, "hinted": hinted}












_DEFAULT_PACING = {
    "enabled": True,
    "min_gap": 4.0,
    "max_gap": 9.0,
    "burst": 10,
    "burst_rest_min": 25.0,
    "burst_rest_max": 45.0,
}


def _pacing_config():

    cfg = dict(_DEFAULT_PACING)
    try:
        from scripts.profile_loader import get_profile
        _prof = get_profile() or {}
        _pace = _prof.get('pacing') if isinstance(_prof, dict) else None
        if isinstance(_pace, dict):
            for k in _DEFAULT_PACING:
                if _pace.get(k) is not None:
                    cfg[k] = _pace[k]
    except Exception:
        pass
    try:
        cfg['min_gap'] = max(0.0, float(cfg['min_gap']))
        cfg['max_gap'] = max(cfg['min_gap'], float(cfg['max_gap']))
        cfg['burst'] = int(cfg['burst'])
        cfg['burst_rest_min'] = max(0.0, float(cfg['burst_rest_min']))
        cfg['burst_rest_max'] = max(cfg['burst_rest_min'], float(cfg['burst_rest_max']))
        cfg['enabled'] = bool(cfg['enabled'])
    except Exception:
        cfg = dict(_DEFAULT_PACING)
    return cfg


def _pace_before_deliver(progress):

    import random
    cfg = _pacing_config()
    if not cfg.get('enabled') or not isinstance(progress, dict):
        return 0.0
    pace = progress.get('deliver_pace')
    if not isinstance(pace, dict):
        return 0.0
    rest = 0.0
    try:
        last_ts = float(pace.get('last_ts') or 0)
        burst_cnt = int(pace.get('burst_count') or 0)
        gap = random.uniform(cfg['min_gap'], cfg['max_gap'])
        if last_ts > 0:
            idle = time.time() - last_ts
            if idle < gap:
                rest = round(gap - idle, 2)
        if cfg['burst'] > 0 and burst_cnt > 0 and burst_cnt % cfg['burst'] == 0:
            rest += round(random.uniform(cfg['burst_rest_min'], cfg['burst_rest_max']), 2)
        if rest > 0:
            idle_shown = max(0.0, time.time() - last_ts) if last_ts else 0.0
            print(f"[串行] 节奏: 距上次投递 {idle_shown:.1f}s，补休 {rest:.1f}s"
                  f"（已连投 {burst_cnt} 份）")
            time.sleep(rest)
    except Exception as e:
        print(f"[串行] WARN 节奏控制异常(已跳过): {e}")
        return 0.0
    return rest


def _pace_after_deliver(progress, status):

    if not isinstance(progress, dict):
        return
    try:
        if not _pacing_config().get('enabled'):
            return
        pace = progress.get('deliver_pace')
        if not isinstance(pace, dict):
            pace = {}
        pace['last_ts'] = time.time()
        if status == 'success':
            pace['burst_count'] = int(pace.get('burst_count') or 0) + 1
        progress['deliver_pace'] = pace
    except Exception:
        pass


def _classify_evidence(detail):








    _d = str(detail or '')




    if '留在此页已点击' in _d:
        return 'strong'


    if '发送招呼+留在此页' in _d:
        return 'strong'
    if '弱证据' in _d:
        return 'weak'


    if '继续沟通' in _d or '已发送招呼' in _d:
        return 'strong'
    if '(全页)' in _d:
        return 'weak'

    if '无弹窗证据' in _d or '未抓到回执文本' in _d:
        return 'none'
    return 'none'


def _empty_serial_progress():

    return {
        "current_index": 0,
        "total": 0,
        "processed": [],
        "results": [],
        "batch_num": 0,
        "fatal_stop": False,
        "fatal_reason": "",
        "target_met": False,
        "consecutive_unknown_count": 0,
        "consecutive_comm_count": 0,
        "weak_evidence_count": 0,
        "stop_reason": "",
        "stop_label": "",
        "stop_detail": "",
        "stop_manual": False,
        "stop_at": "",
    }


def _load_serial_progress_checked():






    data = atomic_load_json(SERIAL_PROGRESS, default=None, label="serial_progress")
    if isinstance(data, dict):
        return data, False
    if not os.path.exists(SERIAL_PROGRESS):
        return _empty_serial_progress(), False

    raw = ""
    try:
        with open(SERIAL_PROGRESS, "r", encoding="utf-8-sig", errors="replace") as f:
            raw = f.read().strip()
    except OSError:
        raw = ""
    return _empty_serial_progress(), raw != "null"


def load_serial_progress():







    data = atomic_load_json(SERIAL_PROGRESS, default=None, label="serial_progress")
    if isinstance(data, dict):
        return data
    return _empty_serial_progress()




_DELIVERED_IDS_CACHE = None





TERMINAL_FAIL_PATTERNS = _TERMINAL_FAIL_PATTERNS
TRANSIENT_FAIL_HINTS = _TRANSIENT_FAIL_HINTS


def _is_terminal_fail(text):
    return is_terminal_fail_text(text)


def _delivered_ids():






    global _DELIVERED_IDS_CACHE
    if _DELIVERED_IDS_CACHE is not None:
        return _DELIVERED_IDS_CACHE
    ids = set()
    try:
        from scripts import stats_core as _sc
        _st = _sc.compute(WORK_DIR)
        for _r in (_st.get("delivered") or []):
            _jid = _r.get("job_id") or _r.get("jobId")
            if _jid:
                ids.add(_jid)
        for _r in (_st.get("failed") or []):
            _text = " ".join(str(_r.get(k) or "") for k in
                             ("detail", "reason", "deliver_detail", "deliver_status"))
            if not _is_terminal_fail(_text):
                continue
            _jid = _r.get("job_id") or _r.get("jobId")
            if _jid:
                ids.add(_jid)
    except Exception as _e:
        print(f"[串行] 去重台账读取失败(降级为无去重): {_e}")
    _DELIVERED_IDS_CACHE = ids
    return ids


def invalidate_delivered_cache():

    global _DELIVERED_IDS_CACHE
    _DELIVERED_IDS_CACHE = None










def save_serial_progress(progress):







    atomic_dump_json(SERIAL_PROGRESS, progress)
    try:
        from scripts import stats_core as _sc_sync
        _sc_sync.save_unified(_sc_sync.compute())
    except Exception:
        pass





def load_recent_results():

    try:
        data = atomic_load_json(RECENT_RESULTS, default=[], label="recent_results")
    except Exception:
        return []
    if isinstance(data, dict):
        data = data.get('results') or []
    return data if isinstance(data, list) else []


READ_LOG = os.path.join(WORK_DIR, "read_log.json")


def _log_read_index(index, job_id=None):




    try:
        data = []
        if os.path.exists(READ_LOG):
            try:
                with open(READ_LOG, "r", encoding="utf-8") as f:
                    data = json.load(f) or []
            except Exception:
                data = []
        try:
            data = [d for d in data if str(d.get("index")) != str(index)]
        except Exception:
            data = []
        data.append({"index": int(index), "jobId": job_id,
                     "at": time.strftime("%Y-%m-%d %H:%M:%S")})
        atomic_dump_json(READ_LOG, data, indent=2)
    except Exception:
        pass


def _reset_read_log():
    try:
        atomic_dump_json(READ_LOG, [], indent=2)
    except Exception:
        pass


def _pending_decided_indices():

    try:
        data = json.load(open(READ_LOG, encoding="utf-8")) or []
    except Exception:
        data = []
    try:
        sp = load_serial_progress() or {}
        done = set()
        for r in (sp.get("results") or []):
            try:
                done.add(int(r.get("index")))
            except Exception:
                pass
    except Exception:
        done = set()
    out = []
    try:
        data = sorted(data, key=lambda x: str(x.get("at") or ""), reverse=True)
    except Exception:
        pass
    for d in data:
        try:
            i = int(d.get("index"))
        except Exception:
            continue
        if i not in done and i not in out:
            out.append(i)
    return out


def _append_recent_result(entry):

    if not isinstance(entry, dict):
        return
    try:
        items = load_recent_results()
        rec = dict(entry)



        if not rec.get('keyword'):
            try:
                rec['keyword'] = (load_page_state() or {}).get('current_keyword', '') or ''
            except Exception:
                rec['keyword'] = ''
        rec['recorded_at'] = time.strftime('%Y-%m-%d %H:%M:%S')
        items.append(rec)
        if len(items) > RECENT_RESULTS_KEEP:
            items = items[-RECENT_RESULTS_KEEP:]
        atomic_dump_json(RECENT_RESULTS, items, indent=2)
    except Exception as e:
        print(f"[串行] 警告: 最近结果留档失败 {e}")



SKIPPED_BACKFILL_KEY = 'skipped_backfill'


def _backfill_unprocessed_as_skipped(jobs, progress, stop_code='target_reached',
                                     exclude_index=None):










    if not isinstance(progress, dict):
        return 0
    jobs = jobs or []
    _done = set()
    for _i in (progress.get('processed') or []):
        try:
            _done.add(int(_i))
        except (TypeError, ValueError):
            continue
    _results = progress.setdefault('results', [])
    _already = set()
    for _r in _results:
        if isinstance(_r, dict) and _r.get('skip_kind') == stop_code:
            try:
                _already.add(int(_r.get('index')))
            except (TypeError, ValueError):
                continue
    _now = time.strftime('%Y-%m-%d %H:%M:%S')
    _skipped = []
    for _i, _job in enumerate(jobs, start=1):
        if _i in _done or _i in _already or _i == exclude_index:
            continue
        _job = _job if isinstance(_job, dict) else {}
        _results.append({
            'index': _i,
            'jobId': str(_job.get('jobId') or ''),
            'title': _job.get('title') or '',
            'company': (_job.get('company') or '').strip(),
            'salary': (_job.get('salary') or '').strip(),
            'industry': (_job.get('industry') or '').strip(),
            'decision': '',
            'reason': '未投递: 日目标已达成停机，本轮剩余岗位未处理',
            'page_order': _job.get('page_order', '?'),
            'deliver_status': 'skipped',
            'deliver_detail': '未投递(日目标达成停机, 本轮未处理)',
            'skip_kind': stop_code,
            'skipped_at': _now,
        })
        _done.add(_i)
        _skipped.append(_i)
    if not _skipped:
        return 0
    progress['processed'] = sorted(_done)
    progress[SKIPPED_BACKFILL_KEY] = {
        'stop_code': stop_code,
        'count': len(_skipped),
        'indexes': _skipped,
        'at': _now,
    }
    return len(_skipped)



ARTIFACT_FINALIZE_MODES = ('keep', 'archive', 'clean')
ARTIFACT_MODE = 'keep'
ARTIFACT_ARCHIVE_ROOT = os.path.join(WORK_DIR, '_archive')


def _runtime_artifact_groups():

    import glob

    groups = {'evidence': [], 'jd_snapshots': [], 'decisions': [], 'runtime_state': []}
    _ev = os.path.join(WORK_DIR, 'evidence')
    if os.path.isdir(_ev):
        groups['evidence'].append(_ev)
    for _pat in ('current_jd_*.json',):
        for _p in sorted(glob.glob(os.path.join(WORK_DIR, _pat))):
            if os.path.isfile(_p) and _p not in groups['jd_snapshots']:
                groups['jd_snapshots'].append(_p)
    _dd = globals().get('DECISION_DIR') or os.path.join(WORK_DIR, 'decisions')
    if os.path.isdir(_dd):
        groups['decisions'].append(_dd)
    for _pat in ('decision.json', 'decision_evidence_*.json', 'decision_sub_*.json'):
        for _p in sorted(glob.glob(os.path.join(WORK_DIR, _pat))):
            if os.path.isfile(_p) and _p not in groups['decisions']:
                groups['decisions'].append(_p)













    for _pat in ('jd_to_read.json', 'page_window.json', 'page_state.json',
                 'page_probe.json', 'read_log.json', 'decision_last.json',
                 'decision_guard.json', 'no_new_streak.json', 'batch_state.json'):
        for _p in sorted(glob.glob(os.path.join(WORK_DIR, _pat))):
            if os.path.isfile(_p) and _p not in groups['runtime_state']:
                groups['runtime_state'].append(_p)
    return {_k: _v for _k, _v in groups.items() if _v}


def _finalize_run_artifacts(mode=None):







    import shutil

    _mode = str(mode if mode is not None else ARTIFACT_MODE or 'keep').strip().lower()
    if _mode not in ARTIFACT_FINALIZE_MODES:
        print(f"[收尾] ⚠ 未知的中间产物处理模式 {mode!r}，已按 keep 处理")
        _mode = 'keep'
    _groups = _runtime_artifact_groups()
    _total = sum(len(_v) for _v in _groups.values())

    if _mode == 'keep':
        print(f"[收尾] 运行中间产物: 保留现状（检出 {_total} 项：evidence/、current_jd_<N>.json、"
              f"decisions/、运行现场文件 jd_to_read/page_window/decision_last 等）；"
              f"如需归档或清理请加 --finalize-artifacts archive|clean")
        return {'mode': 'keep', 'total': _total, 'archived': 0, 'cleaned': 0, 'failed': 0, 'dest': ''}

    if _mode == 'archive':
        _dest = os.path.join(ARTIFACT_ARCHIVE_ROOT, 'run_' + time.strftime('%Y%m%d_%H%M%S'))
        try:
            os.makedirs(_dest, exist_ok=True)
        except Exception as e:
            print(f"[收尾] ⚠ 归档目录创建失败 {_dest}: {e}（未归档任何文件）")
            return {'mode': 'archive', 'archived': 0, 'failed': _total, 'dest': ''}
        _ok, _fail = 0, []
        for _paths in _groups.values():
            for _src in _paths:
                try:
                    shutil.move(_src, os.path.join(_dest, os.path.basename(_src)))
                    _ok += 1
                except Exception as e:
                    _fail.append(f"{os.path.basename(_src)}: {e}")
        print(f"[收尾] 运行中间产物已归档 {_ok} 项 → {_dest}")
        if _fail:
            print(f"[收尾] ⚠ 归档失败 {len(_fail)} 项: {_fail[0]}")
        return {'mode': 'archive', 'archived': _ok, 'failed': len(_fail), 'dest': _dest}

    _ok, _fail = 0, []
    for _paths in _groups.values():
        for _src in _paths:
            try:
                if os.path.isdir(_src):
                    shutil.rmtree(_src)
                else:
                    os.remove(_src)
                _ok += 1
            except Exception as e:
                _fail.append(f"{os.path.basename(_src)}: {e}")
    print(f"[收尾] 运行中间产物已清理 {_ok} 项"
          f"（decision_audit.jsonl / serial_progress.json / 投递汇总.html 等永久数据保留）")
    if _fail:
        print(f"[收尾] ⚠ 清理失败 {len(_fail)} 项: {_fail[0]}")
    return {'mode': 'clean', 'cleaned': _ok, 'failed': len(_fail), 'archived': 0, 'dest': ''}


def _recent_result_rows(fallback_results=None, limit=10):





    items = load_recent_results()
    if not items:
        items = list(fallback_results or [])
    if not items:
        return [], 0
    lines = []
    for r in items[-limit:]:
        icon = '✓' if r.get('deliver_status') == 'success' else '✗' if r.get('decision') == 'REJECT' else '?'
        _lvl = r.get('evidence_level') or ''
        _ts = str(r.get('recorded_at') or '')
        _kw = str(r.get('keyword') or '').strip()
        lines.append(f"  {icon} [{r.get('index', '')}] {str(r.get('title') or '')[:25]} → "
                     f"{r.get('decision', '')} ({r.get('deliver_status', '')})"
                     + (f" @{_kw[:8]}" if _kw else "")
                     + (f" 佐证:{_lvl}" if _lvl else "")
                     + (f"  {_ts[5:16]}" if _ts else ""))
    return lines, len(items)


def _read_json_file(path, label, log_tag="[决策]"):






    if not path:
        return ''
    try:
        with open(path, "r", encoding="utf-8-sig") as _f:
            raw = _f.read()
        json.loads(raw)
        return raw
    except Exception as _e:
        print(f"{log_tag} ⚠ {label} 文件不可用({path}): {_e}")
        return ""


def _next_pending_index(jobs, processed):






    total = len(jobs or [])
    done = set()
    for x in (processed or []):
        try:
            done.add(int(x))
        except (TypeError, ValueError):
            continue
    for i in range(1, total + 1):
        if i in done:
            continue



        if (jobs[i - 1] or {}).get('skip'):
            continue
        return i
    return None






def _halt(code, detail='', progress=None, fatal=True):








    prog = progress if progress is not None else load_serial_progress()
    prog.update(new_stop_record(code, detail))
    if fatal:
        prog['fatal_stop'] = True
        prog['fatal_reason'] = detail
    save_serial_progress(prog)
    print(f"[停机] ★ 原因码: {stop_describe(code, detail)}")
    _hint = stop_hint(code)
    if _hint:
        print(f"[停机] 处置建议: {_hint}")
    if stop_is_manual(code):
        print("[停机] 该原因码需人工介入：确认页面/账号正常后执行"
              " python serial_loop.py --step init --ack-risk")
    return prog


def _halt_state():




    prog = load_serial_progress()
    code = prog.get('stop_reason') or ''
    if not code:
        if prog.get('fatal_stop'):
            return True, '', prog.get('fatal_reason', '')
        return False, '', ''
    if prog.get('stop_manual') or stop_is_manual(code) or prog.get('fatal_stop'):
        return True, code, prog.get('stop_detail', '')
    return False, code, prog.get('stop_detail', '')


def _halt_guard(step_name=''):




    blocked, code, detail = _halt_state()
    if not blocked:
        return False
    print(f"[停机] ⛔ 流水线处于停机状态，拒绝执行 {step_name or '当前步骤'}")
    if code:
        print(f"[停机] 原因码: {stop_describe(code, detail)}")
        _hint = stop_hint(code)
        if _hint:
            print(f"[停机] 处置建议: {_hint}")
    else:
        print(f"[停机] 历史停机原因: {detail or '未记录'}")
    print("[停机] 人工确认页面/账号正常后执行: "
          "python serial_loop.py --step init --ack-risk")
    return True


def ack_stop(note=''):

    prog = load_serial_progress()
    old = prog.get('stop_reason') or ''
    if not old and not prog.get('fatal_stop'):
        print("[停机] 当前无停机标记，无需清除")
        return False
    prog['fatal_stop'] = False
    prog['fatal_reason'] = ''
    for _k in ('stop_reason', 'stop_label', 'stop_detail', 'stop_at'):
        prog[_k] = ''
    prog['stop_manual'] = False
    prog['ack_at'] = time.strftime('%Y-%m-%d %H:%M:%S')
    prog['ack_note'] = note
    save_serial_progress(prog)
    print(f"[停机] 已人工确认，清除停机标记（原原因码: {old or '未记录'}）")
    return True


def load_jobs():





    jobs = atomic_load_json(JD_TO_READ, default=None, label="jd_to_read")

    if isinstance(jobs, dict):
        jobs = jobs.get('jobs') or jobs.get('data') or []
    if not isinstance(jobs, list):
        return []

    if jobs and 'page_order' in jobs[0]:
        jobs.sort(key=lambda x: x.get('page_order', 0))
    return jobs







def _eff_target():






    try:
        from scripts.profile_loader import effective_daily_target as _edt
        return int(_edt(DAILY_TARGET))
    except Exception:
        return int(DAILY_TARGET)


def _format_target_breakdown(base, done, extra_raw, total):















    base = int(base or 0)
    done = int(done or 0)
    extra_raw = int(extra_raw or 0)
    total = int(total or 0)
    if extra_raw == 0:
        lines = [f"[初始化] ★ 投递目标: {base} 份（基础日目标，今日未设临时配额）"]
        if done > base:
            lines.append(f"[初始化]   今日已投 {done} 份（已超基础目标）；"
                         f"如需继续投递请用 --extra 追加，追加部分叠加在今日已投之上")
        return lines
    if done > base and total == done + extra_raw:
        return [
            f"[初始化] ★ 投递目标: {total} 份",
            f"[初始化]   拆解: 今日已投 {done} + 今日临时配额 {extra_raw:+d} = {total} 份",
            f"[初始化]   说明: 今日已投 {done} 份已超过基础日目标 {base} 份，"
            f"临时配额叠加在已投数之上，不重复补投已完成部分",
        ]
    if done <= base and total == base + extra_raw:
        return [
            f"[初始化] ★ 投递目标: {total} 份",
            f"[初始化]   拆解: 基础日目标 {base} + 今日临时配额 {extra_raw:+d} = {total} 份",
        ]
    return [
        f"[初始化] ★ 投递目标: {total} 份",
        f"[初始化]   今日已投 {done} 份，剩余 {max(0, total - done)} 份"
        f"（配额文件与原始输入不一致，不展示拆解算式）",
    ]


_INIT_ROTATE_KEEP = {'decision_guard.json', 'stream_progress.json'}


def _init_rotate_stale_state():






    import shutil
    import time as _time

    _dd = globals().get('DECISION_DIR') or os.path.join(WORK_DIR, 'decisions')
    _stamp = _time.strftime('%Y%m%d-%H%M%S')
    _dest = os.path.join(WORK_DIR, 'archive', 'init_{0}'.format(_stamp))
    moved_dec = 0
    moved_snap = 0
    try:
        os.makedirs(_dest, exist_ok=True)
    except Exception as _e:
        print(f"[初始化] ⚠ 代次隔离归档目录创建失败，本轮不做搬移: {_e}")
        return 0, 0


    try:
        if os.path.isdir(_dd):
            _names = [n for n in sorted(os.listdir(_dd))
                      if os.path.isfile(os.path.join(_dd, n))]
            if _names:
                _tgt = os.path.join(_dest, 'decisions')
                os.makedirs(_tgt, exist_ok=True)
                for _n in _names:
                    try:
                        shutil.move(os.path.join(_dd, _n), os.path.join(_tgt, _n))
                        moved_dec += 1
                    except Exception:
                        continue
    except Exception as _e:
        print(f"[初始化] ⚠ decisions 目录归档异常: {_e}")


    try:
        _snaps = []
        if os.path.isdir(WORK_DIR):
            for _n in sorted(os.listdir(WORK_DIR)):
                _lower = _n.lower()
                if not _lower.endswith('.json') or _n in _INIT_ROTATE_KEEP:
                    continue
                if _lower.startswith('decision') or _lower.startswith('current_jd'):
                    if os.path.isfile(os.path.join(WORK_DIR, _n)):
                        _snaps.append(_n)
        for _n in _snaps:
            try:
                shutil.move(os.path.join(WORK_DIR, _n), os.path.join(_dest, _n))
                moved_snap += 1
            except Exception:
                continue
    except Exception as _e:
        print(f"[初始化] ⚠ 运行快照归档异常: {_e}")

    if moved_dec or moved_snap:
        print(f"[初始化] 代次隔离: 已归档上一轮决策 {moved_dec} 个、运行快照 {moved_snap} 个 → {_dest}")
        print("[初始化] 投递台账 / 审计 / 汇总等永久数据未做任何搬移")
    else:
        print("[初始化] 代次隔离: 无上一轮决策与运行快照残留")
    return moved_dec, moved_snap


def step_init(city_code=_PROFILE_CITY):







    print("[初始化] ═══ v5.0 三层循环投递系统启动 ═══")


    print(f"[初始化] 工作目录: {WORK_DIR}（来源: {WORK_DIR_SOURCE}）")
    _cf_ok, _cf_errs = selfcheck_configs()
    if not _cf_ok:
        print("[初始化] ⛔ 配置自检未通过，已停止。按上面的文件名与行列号修好后再 init。")
        return False

    snap = ent.gate_at_start()
    print(f"[授权] {snap['title']} | 适配数据 {snap['plan_version'] or '未加载'}（{snap['plan_source']}）")
    for _line in _runtime_params_lines():
        print(f"[运行参数] {_line}")
    if not snap["allowed"]:
        print(f"[授权] {snap['detail']}")
        print("[授权] 拿到码后执行: python scripts/entitlement.py --activate <CODE>")
        if snap["wechat_id"]:
            print(f"[授权] 联系方式: {snap['wechat_id']}")
        print("[授权] init 已停止；已经在跑的流水线不会被动到。")
        return False


    if not health_check():
        print("[初始化] ERROR: WebBridge 不可达")
        print("[初始化] 请先运行: python env_check.py")
        return False







    _tab_ok, _tid, _tloc, _terr = ensure_active_tab_ex(expect_url="", cleanup=True,
                                                       record_target=True)
    if not _tab_ok:
        print(f"[初始化] ERROR: 标签页校验失败 - {_terr}")
        return False
    print(f"[初始化] 目标页已登记: tab={_tid} {(_tloc or '')[:80]}")

    print("[初始化] WebBridge 环境正常")

    _pre = probe_page_state()
    _pv = str(_pre.get("verdict") or "")
    if _pv in ("READY", "PARTIAL", "READY_NO_QUEUE"):
        _plabel = _VERDICT_LABEL.get(_pv, _pv)
        print(f"\n[初始化] ⚠ 注意: 接手前页面还有可复用的断点现场（{_plabel}）")
        print(f"[初始化]   依据: {_pre.get('reason') or '-'}")
        print("[初始化]   init 会清空本机队列与进度，这个断点会被丢弃")
        print("[初始化]   只想接着投的话，请先 --step probe 看建议，不要跑 init")

    reset_state()
    reset_page_state()


    _init_rotate_stale_state()


    _safe_clear(SERIAL_PROGRESS)
    _safe_clear(JD_TO_READ)


    reset_summary_open_state()


    print("[初始化] 导航到推荐页...")
    page_state = load_page_state()
    page_state['page_type'] = 'recommend'
    page_state['current_keyword'] = ''
    page_state['pages_processed'] = 1


    pm = ProgressManager(PROGRESS_FILE)
    pm.load()


    try:
        from scripts import stats_core as _sc_base
        _base0 = int(_sc_base.compute()['cumulative']['success'])
    except Exception:
        _base0 = len(getattr(pm, 'delivered', []))
    page_state['page_start_delivered'] = _base0
    save_page_state(page_state)

    if not navigate_to_recommend(city_code):
        print("[初始化] ERROR: 导航到推荐页失败")
        return False




    print(f"\n[初始化] ★ 推荐页已就绪")


    try:
        from scripts.profile_loader import effective_daily_target as _edt
        from scripts.profile_loader import get_daily_extra_raw as _gder
        _tgt_show = _edt(DAILY_TARGET)
        _extra_show = int(_gder() or 0)
    except Exception:
        _tgt_show = DAILY_TARGET
        _extra_show = 0


    _today_done_show = 0
    try:
        from scripts import stats_core as _sc0
        try:
            _tj0 = (_sc0.compute(WORK_DIR) or {}).get('today') or {}
        except TypeError:
            _tj0 = (_sc0.compute() or {}).get('today') or {}
        _today_done_show = int(_tj0.get('success_effective') or _tj0.get('success') or 0)
    except Exception:
        _today_done_show = 0
    for _line in _format_target_breakdown(DAILY_TARGET, _today_done_show,
                                          _extra_show, _tgt_show):
        print(_line)
    print(f"[初始化] ★ 下一步: python serial_loop.py --step next-batch")
    print(f"[初始化] ★ 然后AI对本批岗位做语义初筛，逐条 --step read/decide")

    _reset_read_log()

    return True


def _pool_done():

    try:
        _s = get_state() or {}
        _c = int(_s.get("total_cards", 0) or 0)
        _n = int(_s.get("pool_target", RECOMMEND_POOL_TARGET) or RECOMMEND_POOL_TARGET)
        return _c >= _n
    except (TypeError, ValueError):
        return False


def step_evolve(city_code=_PROFILE_CITY, force=False):












    target_check = check_delivery_target(PROGRESS_FILE)
    if target_check["target_met"]:
        print(f"[进化] ★ 今日投递目标 {_eff_target()} 份已达成！无需继续搜索")

        print(f"[进化] ★ 自动生成投递汇总...")
        step_finish()
        return True


    _es = get_state() or {}
    _scrolls = int(_es.get("total_scrolls", 0) or 0)
    _extracted = int(_es.get("total_extracted", 0) or 0)
    _cards = int(_es.get("total_cards", 0) or 0)
    _left = max(0, MAX_TOTAL_SCROLLS - _scrolls)



    _streak_n, _streak_kw = _streak_load()
    _streak_ok = _streak_n >= 2


    _pool_need = int(_es.get("pool_target", RECOMMEND_POOL_TARGET) or RECOMMEND_POOL_TARGET)
    _pool_ok = _cards >= _pool_need

    if not _pool_ok:
        print(f"\n[进化] ⛔ 拒绝进入关键词进化: 推荐池未加载满 "
              f"{_cards}/{_pool_need} 个岗位")
        print(f"[进化]   规则: 推荐池必须滚满 {_pool_need} 个才叫穷尽，"
              f"连续无新增不算穷尽依据")
        print(f"[进化]   滚动进度: 已滑 {_scrolls}/{MAX_TOTAL_SCROLLS} 次（还可滑 {_left} 次）")
        if force:
            print(f"[进化] ⚠ 已用 --force 跳过池容量门禁，请自行承担低命中风险")
        else:
            print(f"[进化] ★ 下一步继续同一页把池子滚满: python serial_loop.py --step next-batch")
            print(f"[进化]   若 just next-batch 返回 pool_incomplete，请先人工确认推荐页是否掉登录/被风控")
            return False
        _expired_note = True
    elif not is_exhausted() and _streak_ok and not force:
        print(f"\n[进化] ✓ 连续 {_streak_n} 批滚动无新增（关键词: {_streak_kw or '当前词'}），"
              f"认定本关键词已挖尽，放行换词")
        _expired_note = True
    else:
        _expired_note = False
    if not is_exhausted() and not _expired_note:
        print(f"\n[进化] ⛔ 拒绝进入关键词进化: 当前页面尚未穷尽")
        print(f"[进化]   滚动进度: 已滑 {_scrolls}/{MAX_TOTAL_SCROLLS} 次（还可滑 {_left} 次）")
        print(f"[进化]   已提取岗位: {_extracted} 条 | 页面卡片: {_cards} 条")
        if not force:
            print(f"[进化] ★ 铁律: 推荐池必须滚满 {_pool_need} 个岗位才算穷尽，才允许换关键词。")
            print(f"[进化]   提前换词会让推荐池大量岗位没被读到，投递命中率会明显下降。")
            print(f"[进化] ★ 下一步继续同一页: python serial_loop.py --step next-batch")
            print(f"[进化]   确需强行跳词（调试用）: 上面命令换成 --step evolve --force")
            return False
        print(f"[进化] ⚠ 已用 --force 跳过穷尽门禁，请自行承担低命中风险")
    elif _expired_note:
        pass
    else:
        print(f"[进化] ✓ 页面已穷尽: {_es.get('exhaust_reason') or '?'}"
              f"（滚动 {_scrolls} 次，提取 {_extracted} 条）")


    print("[进化] ═══ 外层循环: 页面已穷尽，开始关键词进化 ═══")
    print(f"\n[进化] 步骤1: 评估当前页面投递结果")
    eval_result = evaluate_page_results()

    print(f"\n[进化] 评估结果:")
    print(f"  本页面投递: {eval_result['page_delivered']} 份")
    print(f"  累计投递: {eval_result['total_delivered']} 份")

    print(f"  今日投递: {target_check.get('today_count', 0)} 份"
          f" (今日还差 {target_check['remaining']} / 日目标 {DAILY_TARGET} 份)")
    print(f"  行业分布: {eval_result['industry_distribution']}")
    print(f"  高频标题词: {eval_result['title_keywords']}")


    print(f"\n[进化] 步骤2: 获取下一个搜索关键词")
    next_kw = get_next_keyword()

    if next_kw:
        print(f"[进化] 找到可用关键词: {next_kw}")
        print(f"\n[进化] ★ AI请确认是否使用此关键词，或用 --step add-keyword 添加自定义关键词")
        print(f"[进化] ★ 确认后运行:")
        print(f"  python serial_loop.py --step navigate-search --keyword \"{next_kw}\"")
        return True
    else:
        print(f"[进化] ⚠ 预定义关键词已全部用完！")
        print(f"[进化] ★ AI需要基于投递结果生成新的搜索关键词")
        print(f"[进化] ★ 参考信息:")
        print(f"  - 成功投递的行业分布: {eval_result['industry_distribution']}")
        print(f"  - 高频标题关键词: {eval_result['title_keywords']}")
        print(f"  - 用户画像偏好: 见 user_profile.json")
        print(f"\n[进化] ★ AI生成新关键词后运行:")
        print(f"  python serial_loop.py --step add-keyword --keyword \"新关键词\"")
        print(f"  python serial_loop.py --step navigate-search --keyword \"新关键词\"")
        return False


def step_navigate_search(keyword, city_code=_PROFILE_CITY, force=False):




    print(f"[搜索] ═══ 导航到搜索结果页: {keyword} ═══")
    _gate_ok, _cards, _need, _hint = recommend_pool_gate()
    if not _gate_ok and not force:
        print(f"[搜索] ⛔ 拒绝进入关键词搜索: 推荐页还没看完（{_cards}/{_need}）")
        print(f"[搜索]   口径: 每次搜关键词之前，必须先把推荐页滚满 {_need} 个（=推荐页看完），才允许去搜关键词。")
        print(f"[搜索]   投递本身不受此限，受限的只是「进入关键词搜索」这一步。")
        print(f"[搜索] ★ 下一步继续同一页滚满: python serial_loop.py --step next-batch")
        print(f"[搜索]   确需强行跳词（调试用）: 命令末尾加 --force")
        return False
    if not _gate_ok and force:
        print(f"[搜索] ⚠ 已用 --force 跳过推荐页穷尽门禁（{_cards}/{_need}），请自行承担低命中风险")
    elif _hint:
        print(f"[搜索] · 门禁放行: {_hint}")

    _streak_reset()

    if not health_check():
        print("[搜索] ERROR: WebBridge 不可达")
        return False


    ok, clean_kw = navigate_to_search(keyword, city_code)
    if not ok:
        print(f"[搜索] ERROR: 导航到搜索页失败 (关键词: {keyword})")
        print(f"[搜索] 该关键词可能无搜索结果，请尝试其他关键词")
        return False




    mark_keyword_tried(clean_kw)


    page_state = load_page_state()
    page_state['page_type'] = 'search'
    page_state['current_keyword'] = keyword
    page_state['pages_processed'] = page_state.get('pages_processed', 0) + 1


    pm = ProgressManager(PROGRESS_FILE)
    pm.load()


    try:
        from scripts import stats_core as _sc_base
        _base0 = int(_sc_base.compute()['cumulative']['success'])
    except Exception:
        _base0 = len(getattr(pm, 'delivered', []))
    page_state['page_start_delivered'] = _base0
    save_page_state(page_state)


    reset_state()



    try:
        if os.path.exists(PAGE_WINDOW):
            os.remove(PAGE_WINDOW)
            print(f"[搜索] 已作废旧页面对齐窗口: {os.path.basename(PAGE_WINDOW)}")
    except Exception as _e:
        print(f"[搜索] ⚠ 作废旧窗口失败: {_e}")

    print(f"\n[搜索] ★ 搜索结果页已就绪")
    print(f"[搜索] ★ 页面类型: 搜索页")
    print(f"[搜索] ★ 关键词: {keyword}")
    print(f"[搜索] ★ 已处理页面数: {page_state['pages_processed']}")
    print(f"[搜索] ★ 下一步: python serial_loop.py --step next-batch")

    return True


def step_add_keyword(keyword):

    add_evolved_keyword(keyword)
    print(f"[进化] 已添加新关键词: {keyword}")
    print(f"[进化] 下一步: python serial_loop.py --step navigate-search --keyword \"{keyword}\"")






def build_page_window(total_cards=None):














    cache = []
    if os.path.exists(SURFACE_CACHE):
        try:
            with open(SURFACE_CACHE, "r", encoding="utf-8-sig") as f:
                cache = json.load(f) or []
        except Exception:
            cache = []




    dom_cards = []
    try:
        dom_cards = _dom_cards() or []
    except Exception:
        dom_cards = []

    if dom_cards:
        source = dom_cards
        total_cards = len(dom_cards)

        if cache:
            n = min(len(source), len(cache))
            for k in range(n):
                cache[len(cache) - n + k] = {**cache[len(cache) - n + k], **source[k]}
            try:
                atomic_dump_json(SURFACE_CACHE, cache, indent=None)
            except Exception:
                pass
    else:
        if not cache:
            return None
        if total_cards is None:
            try:
                total_cards = int(get_state().get("total_cards") or 0)
            except Exception:
                total_cards = 0
        if not total_cards or total_cards > len(cache):
            total_cards = len(cache)
        source = cache[-total_cards:]

    jobs = []
    for pos, j in enumerate(source, start=1):
        jobs.append({
            "page_index": pos,
            "jobId": j.get("jobId", ""),
            "title": j.get("title", ""),
            "salary": j.get("salary", ""),
            "salary_max_k": j.get("salary_max_k") or job_filter.parse_salary_max_k(j.get("salary", "")),
            "company": j.get("company", ""),
            "industry": j.get("industry", ""),
            "city": j.get("city", ""),
        })

    _w_type, _w_kw = _window_page_tag()
    window = {
        "total_cards": len(jobs),
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "queue_epoch": _queue_epoch_new(),
        "queue_epoch_at": time.strftime("%Y-%m-%d %H:%M:%S"),

        "page_type": _w_type,
        "keyword": _w_kw,
        "first_job_id": jobs[0]["jobId"] if jobs else "",
        "jobs": jobs,
    }
    atomic_dump_json(PAGE_WINDOW, window, indent=2)
    return window






EMPTY_STREAK_FILE = os.path.join(WORK_DIR, "no_new_streak.json")


def _streak_load():

    try:
        data = atomic_load_json(EMPTY_STREAK_FILE, default={}, label="no_new_streak") or {}
        return int(data.get("streak") or 0), str(data.get("keyword") or "")
    except Exception:
        return 0, ""


def _streak_bump(keyword=""):
    n, _kw = _streak_load()
    n += 1
    try:
        atomic_dump_json(EMPTY_STREAK_FILE,
                         {"streak": n, "keyword": keyword or _kw,
                          "at": time.strftime('%Y-%m-%d %H:%M:%S')}, indent=2)
    except Exception:
        pass
    return n


def _streak_reset():
    try:
        if os.path.exists(EMPTY_STREAK_FILE):
            os.remove(EMPTY_STREAK_FILE)
    except Exception:
        pass


def step_next_batch():









    if not health_check():
        print("ERROR: WebBridge 不可达")
        return False


    _tab_ok, _tab_reason = ensure_target_tab_or_halt()
    if not _tab_ok:
        print(f"[分批] ⚠ tab 一致性校验失败, 原因码: {_tab_reason}")
        print("[分批] ★ 当前活动页不是本轮登记的目标页, 为避免读错岗位已停止。")
        return False

    _probe = probe_page_state()
    _verdict = str(_probe.get("verdict") or "")

    if _probe.get("stale_exhaust_ignored"):
        if clear_exhausted(f"现场={_verdict}，{_probe.get('reason') or ''}"):
            print("[分批] ⚠ 磁盘上的 exhausted 是过期快照（来自上次运行），已撤销，按现场状态继续")

    if _verdict == "READY":
        _pwin = _window_load() or {}
        print(f"\n[分批] ★ 现场判定: 页面已滚满且队列同代（{_pwin.get('total_cards')} 个），无需重滚")
        print("[分批] ★ 直接续投断点:")
        _p_idx = int((load_serial_progress() or {}).get("current_index", 0) or 0) + 1
        _p_total = int((load_serial_progress() or {}).get("total", 0) or 0)
        if _p_idx > _p_total:
            print("[分批]   队列已走到末尾，如需重建索引: python serial_loop.py --step build-queue")
        else:
            print(f"[分批]   python serial_loop.py --step read --index {_p_idx}")
        print("[分批] ★ 本轮不做任何滚动，避免把已滚好的 450 重置掉")
        return False

    if _verdict == "READY_NO_QUEUE":
        print("\n[分批] ★ 现场判定: 页面已滚到底，但本机没有可对齐的队列")
        print("[分批] ★ 下一步: python serial_loop.py --step build-queue")
        print("[分批] ★ 不要再滚动，否则页面会重置")
        return False

    if _verdict == "MOVED_DEEP":
        print("\n[分批] ⛔ 现场判定: 页面已经滚过了头，但本机没采到那批数据")
        print(f"[分批]   原因: {_probe.get('reason') or ''}")
        print("[分批]   继续往下滚也补不满 450（上方卡片已滚过、取不回来），本轮不做任何滚动")
        print("[分批] ★ 请人工把推荐页刷新回顶部（或换词重来），再重跑 --step next-batch")
        return False

    if is_exhausted():
        state = get_state()
        _cards_now = int(state.get('total_cards', 0) or 0)
        _need_now = int(state.get('pool_target', RECOMMEND_POOL_TARGET) or RECOMMEND_POOL_TARGET)
        if _cards_now < _need_now:
            print(f"\n[分批] ⚠ 穷尽标记失效: 推荐池仅 {_cards_now}/{_need_now}")
            print(f"[分批]   穷尽指标是滚满 {_need_now} 个岗位；该标记来自旧规则（连续无新增），已撤销")
            print(f"[分批] ★ 请重跑 python serial_loop.py --step next-batch 继续加载至{_need_now}")
            return False
        _s = int(state.get('total_scrolls', 0) or 0)
        print(f"[分批] ★ 当前页面已穷尽: {state.get('exhaust_reason', '?')}")
        print(f"[分批] 滚动进度: 已滑 {_s}/{MAX_TOTAL_SCROLLS} 次")
        print(f"[分批] 池容量: {_cards_now}/{_need_now} 个岗位（已满）")
        print(f"[分批] 累计提取 {state.get('total_extracted', 0)} 条")
        print(f"[分批] ★ 进入外层循环: python serial_loop.py --step evolve")
        return False

    result = scroll_next_batch(cache_file=SURFACE_CACHE)




    if result.get("error") == "no_cards":
        print("\n[分批] ⛔ 页面上没有任何岗位卡片（疑似未加载完成或掉登录），本次不做任何变更")
        print("[分批]    请确认浏览器已打开 BOSS 推荐/搜索页且已登录，再重跑 --step next-batch")
        return False

    if str(result.get("error") or "").startswith(("pool_incomplete", "scroll_budget_exhausted")):
        _need_err = int((get_state() or {}).get('pool_target', RECOMMEND_POOL_TARGET) or RECOMMEND_POOL_TARGET)
        _err_now = str(result.get("error") or "")
        print(f"\n[分批] ⛔ 推荐池未加载满: {_err_now}")
        print(f"[分批]   穷尽指标 = 滚满 {_need_err} 个岗位；未达标不判穷尽、不允许 --step evolve")

        _cap_max = MAX_TOTAL_SCROLLS + SCROLL_BUDGET_MAX_EXTRA
        print(f"[分批]   ★ 预算说明（不是死锁）: 滚动预算基础 {MAX_TOTAL_SCROLLS} 次，"
              f"用尽但池未满时自动 +{SCROLL_BUDGET_STEP} 续期（累计最多 +{SCROLL_BUDGET_MAX_EXTRA}，封顶 {_cap_max} 次）")
        if _err_now.startswith("scroll_budget_exhausted"):
            print(f"[分批]   本次是「续期已到顶({_cap_max} 次)仍不满池」，不是预算死锁；"
                  f"按下面步骤处理后重跑会继续加载到 {_cap_max} 次")
        else:
            print(f"[分批]   本次是「强化加载 {STABLE_THRESHOLD} 轮无新增」导致池不增长，"
                  f"与滚动预算无关（预算用尽会自动续期到 {_cap_max} 次）")
        print(f"[分批] ★ 先人工确认推荐页是否正常（登录态/风控/加载卡住），再重跑 --step next-batch")
        print(f"[分批] ★ 如确需强行换词（调试用）: --step evolve --force")
        return False

    if result["new_count"] > 0:
        _streak_reset()
        print(f"\n[分批] ═══ 第{result['batch_num']}批加载完成 ═══")
        print(f"[分批] 新增: {result['new_count']} 条 | 累计提取: {result['total_extracted']} 条")
        print(f"[分批] 页面总卡片: {result['total_cards']} 条 | 穷尽: {result['exhausted']}")
        _ps = get_state() or {}
        _sc = int(_ps.get('total_scrolls', 0) or 0)
        print(f"[分批] 滚动进度: 已滑 {_sc}/{MAX_TOTAL_SCROLLS} 次"
              f"（还可滑 {max(0, MAX_TOTAL_SCROLLS - _sc)} 次）")
        if not result.get("exhausted"):
            print(f"[分批] ⚠ 未穷尽: 处理完本批后必须继续 --step next-batch，不要提前 --step evolve")

        page_state = load_page_state()
        page_type = page_state.get('page_type', 'recommend')
        current_kw = page_state.get('current_keyword', '')



        window = build_page_window(result["total_cards"])
        if window:
            print(f"\n{'='*62}")
            print(f"页面对齐窗口 (索引 = 页面卡片位置, 共{window['total_cards']}条)")
            print(f"页面类型: {page_type}" + (f" | 关键词: {current_kw}" if current_kw else ""))
            print(f"{'='*62}")
            for j in window["jobs"]:
                print(f"  [{j['page_index']:>3}] {j['title'][:25]:<25} {j['salary'][:12]:<12} "
                      f"{j['company'][:15]:<15} {j['industry'][:12]}")
            print(f"\n[分批] ★ 窗口已写入 page_window.json（索引对齐基准）")
        else:
            print(f"\n[分批] ⚠ 缓存为空，无法建立页面对齐窗口，请重新 --step init")

        print(f"\n[分批] ★ 下一步: python serial_loop.py --step build-queue")
        print(f"[分批]   （自动生成与页面等长同序的 jd_to_read.json，含规则层粗筛）")

        progress = load_serial_progress()
        progress["batch_num"] = result["batch_num"]
        progress["total"] = result["total_extracted"]
        save_serial_progress(progress)
    else:
        print(f"[分批] 本批无新岗位")
        _ps_now = get_state() or {}
        _left_now = max(0, MAX_TOTAL_SCROLLS - int(_ps_now.get('total_scrolls', 0) or 0))
        _kw_now = (load_page_state() or {}).get('current_keyword', '')
        _streak_n = 0
        if not result["exhausted"]:
            _streak_n = _streak_bump(_kw_now)
        _ps_pool = get_state() or {}
        _cards_pool = int(_ps_pool.get('total_cards', 0) or 0)
        _need_pool = int(_ps_pool.get('pool_target', RECOMMEND_POOL_TARGET) or RECOMMEND_POOL_TARGET)
        _pool_ready = _cards_pool >= _need_pool
        if result["exhausted"]:
            print(f"[分批] ★ 页面已穷尽：本关键词已挖到底，下一步只有一条命令——")
            print(f"[分批]     python serial_loop.py --step evolve")
            print(f"[分批] ★ 不要再执行 next-batch（页面到底，重复调用只会空转）")
        elif not _pool_ready:
            print(f"[分批] ★ 池容量未达标 {_cards_pool}/{_need_pool}：连续无新增不算穷尽")
            print(f"[分批] ★ 不准 --step evolve 换关键词；必须继续 python serial_loop.py --step next-batch")
            print(f"[分批]   安全阀: 连续 {STABLE_THRESHOLD} 次无新增会触发强化加载；"
                  f"强化后仍不涨则报 pool_incomplete，需人工确认登录态/风控")
        elif _streak_n >= 2:
            print(f"[分批] ★ 连续 {_streak_n} 批无新增且池已满 {_cards_pool}/{_need_pool}")
            print(f"[分批] ★ 下一步: python serial_loop.py --step evolve")
        else:
            print(f"[分批] 池容量 {_cards_pool}/{_need_pool} 已达上限，页面未报穷尽（还可滑 {_left_now} 次）")
            print(f"[分批] 继续 python serial_loop.py --step next-batch，或 --step evolve 换词")


        try:
            from scripts.recommend_loader import probe_pager
            _pg = probe_pager() or {}
            _ps = get_state() or {}
            if _pg.get("has_pager"):
                print(f"[分批] 覆盖诊断: 检测到分页器 第{_pg.get('cur') or '?'}/"
                      f"{_pg.get('total') or '?'}页, 下一页可用={_pg.get('has_next')}")
            else:
                print(f"[分批] 覆盖诊断: 本页无分页器（BOSS 搜索结果单页固定 15 条），"
                      f"该关键词可投岗位已全部抓取")
            print(f"[分批] 覆盖诊断: 本关键词已提取 {_ps.get('total_extracted', 0)} 条、"
                  f"滚动 {_ps.get('total_scrolls', 0)} 次；要扩大覆盖请换/加关键词，"
                  f"而不是重复 next-batch")
        except Exception as _e:
            print(f"[分批] 覆盖诊断跳过({_e})")

    return result["new_count"] > 0


def audit_queue_skips(rejects, audit_dir=None):









    audit_dir = audit_dir or WORK_DIR
    audited, no_id = 0, 0
    for it in rejects or []:
        jid = str(it.get("jobId") or "").strip()
        if not jid:
            no_id += 1
            continue
        try:
            if decision_schema.audit_rule_decision(
                    audit_dir, jid, "REJECT", it.get("rule_reason") or "",
                    kind="queue_skip",
                    job_meta={"index": it.get("page_index", ""),
                              "title": it.get("title", ""),
                              "company": it.get("company", "")}):
                audited += 1
        except Exception as e:
            print(f"[队列] ⚠ 规则排除审计写入失败({it.get('page_index')}): {e}")
    return audited, no_id


def _seen_job_ids():







    seen = set()

    def _add(val):
        v = str(val or '').strip()
        if v:
            seen.add(v)

    try:
        prog = load_serial_progress() or {}
        for r in prog.get('results', []) or []:
            if isinstance(r, dict):
                _add(r.get('jobId') or r.get('job_id'))
    except Exception:
        pass
    try:
        data = atomic_load_json(PROGRESS_FILE, default={}) or {}
        if isinstance(data, dict):
            for key in ('delivered', 'failed'):
                for it in data.get(key, []) or []:
                    if isinstance(it, dict):
                        _add(it.get('jobId') or it.get('job_id'))
    except Exception:
        pass



    try:
        _uni_path = os.path.join(WORK_DIR, stats_core.UNIFIED_FILE)
        _uni = atomic_load_json(_uni_path, default=None, label="delivery_unified")
        if isinstance(_uni, dict):
            for it in _uni.get('delivered') or []:
                if isinstance(it, dict):
                    _add(it.get('jobId') or it.get('job_id'))
        elif os.path.exists(_uni_path):
            print("[队列] ⚠ 统一台账读取失败，跨批去重可能不全: %s" % _uni_path)
    except Exception as e:
        print("[队列] ⚠ 统一台账读取异常，跨批去重可能不全: %s" % e)
    try:
        path = os.path.join(WORK_DIR, 'decision_audit.jsonl')
        if os.path.exists(path):
            with open(path, 'r', encoding='utf-8-sig') as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        row = json.loads(line)
                    except Exception:
                        continue
                    if isinstance(row, dict):
                        _add(row.get('jobId'))
    except Exception:
        pass
    return seen


def step_build_queue(limit=0):









    _tab_ok, _tab_reason = ensure_target_tab_or_halt()
    if not _tab_ok:
        print(f"[队列] ⚠ tab 一致性校验失败, 原因码: {_tab_reason}")
        print("[队列] ★ 当前活动页不是本轮登记的目标页, 为避免读错岗位已停止。")
        return False

    window = None
    if os.path.exists(PAGE_WINDOW):
        try:
            with open(PAGE_WINDOW, "r", encoding="utf-8-sig") as f:
                window = json.load(f)
        except Exception:
            window = None



    if window and window.get("jobs"):
        _ok, _why = _window_matches_page(window)
        if not _ok:
            print(f"[队列] ⚠ 磁盘窗口已失效: {_why}")
            print("[队列] ★ 自动重建对齐窗口（无需再手工删 page_window.json）")
            window = None

    if not window or not window.get("jobs"):
        window = build_page_window()
    if not window or not window.get("jobs"):
        print("ERROR: 无法建立页面对齐窗口（page_window.json 为空）")
        print("★ 请先运行 --step next-batch 采集当前页面")
        return False

    queue, stats = [], {"PASS": 0, "REVIEW": 0, "REJECT": 0}
    rejects, reviews, passes = [], [], []
    seen_ids = _seen_job_ids()
    dups = []
    for j in window["jobs"]:
        r = job_filter.rule_screen(j)
        stats[r["verdict"]] = stats.get(r["verdict"], 0) + 1
        item = dict(j)
        item["page_order"] = j["page_index"] - 1
        item["rule_verdict"] = r["verdict"]
        item["rule_reason"] = r["reason"]
        item["rule_name"] = r["rule"]
        item["skip"] = (r["verdict"] == "REJECT")

        _jid = str(item.get("jobId") or "").strip()
        if _jid and _jid in seen_ids and not item["skip"]:
            item["skip"] = True
            item["rule_verdict"] = "REJECT"
            item["rule_reason"] = "已处理过（跨批去重）"
            item["rule_name"] = "dedup"
            stats[r["verdict"]] = max(0, stats.get(r["verdict"], 0) - 1)
            stats["REJECT"] = stats.get("REJECT", 0) + 1
            dups.append(item)
        queue.append(item)
        if item["skip"]:
            if item["rule_name"] != "dedup":
                rejects.append(item)
        elif r["verdict"] == "REVIEW":
            reviews.append(item)
        elif r["verdict"] == "PASS":
            passes.append(item)

    if limit and limit > 0:
        queue = queue[:limit]

    atomic_dump_json(JD_TO_READ, queue, indent=2)

    _q_epoch = stamp_queue_epoch(note="build-queue")
    if _q_epoch:
        print(f"[队列] 已登记队列代际: {_q_epoch}（read/decide 将校验同代）")


    _audited, _no_id = audit_queue_skips(rejects)
    if rejects:
        print(f"[队列] 规则排除已记审计: 新增 {_audited} / 共 {len(rejects)} 条"
              + (f"（{_no_id} 条缺 jobId 无法回指）" if _no_id else ""))

    print(f"\n[队列] 页面对齐队列已生成: {len(queue)} 条（与页面卡片等长同序）")
    print(f"[队列] 规则层结果: PASS {stats['PASS']} | REVIEW {stats['REVIEW']} | REJECT {stats['REJECT']}")



    try:
        _deliverable = len([q for q in queue if not q.get("skip")])
        _total_n = len(queue)
        _kw_now = (load_page_state() or {}).get("current_keyword", "") or ""
        try:
            from scripts.keyword_evolver import record_keyword_yield as _rky
            _rky(_kw_now, _total_n, _deliverable)
        except Exception as _e:
            print(f"[队列] 产出比记录跳过({_e})")
        _ratio = (_deliverable / float(_total_n)) if _total_n else 0.0
        print(f"[队列] 关键词产出比: 可投 {_deliverable}/{_total_n} 条（{_ratio * 100:.0f}%）"
              + (f" | 词: {_kw_now}" if _kw_now else ""))
        if _total_n and _deliverable == 0:
            if is_exhausted() and _pool_done():
                print("[队列] ★ 本关键词零可投且推荐池已滚满: 不要再逐条 read，直接 --step evolve 换词")
            else:
                print("[队列] ★ 本关键词零可投: 不要再逐条 read（只会一条条撞规则排除）")
                print("[队列]   推荐池没滚满就不算穷尽: 先 --step next-batch 加载满再 --step evolve；"
                      "池未满时 evolve 会被门禁拒")
        elif _total_n and _ratio < 0.15:



            if is_exhausted() and _pool_done():
                print("[队列] ★ 产出比偏低（<15%）且推荐池已滚满: 本批投完直接 --step evolve 换词")
            else:
                print("[队列] ★ 产出比偏低（<15%）: 推荐池还没滚满，先 --step next-batch 继续加载，"
                      "池满后再 --step evolve（池未满时 evolve 会被门禁拒）")
    except Exception as _e:
        print(f"[队列] 产出比统计异常(不影响主流程): {_e}")

    if dups:
        print(f"[队列] 跨批去重: {len(dups)} 条岗位此前已处理过，已标 skip 跳过（不重复计数）")
        for it in dups[:8]:
            print(f"  [{it.get('page_index', 0):>3}] {str(it.get('title', ''))[:24]:<24} 已处理过")
        if len(dups) > 8:
            print(f"  ... 共 {len(dups)} 条")
    print(f"[队列] ★ 索引 N 已锁定为页面第 N 张卡片，逐条 read 期间禁止再调 next-batch")

    if rejects:
        print(f"\n[队列] 规则硬排除（skip，read 时自动跳过，不消耗读取动作）:")
        for it in rejects[:12]:
            print(f"  [{it['page_index']:>3}] {it['title'][:24]:<24} <- {it['rule_reason']}")
        if len(rejects) > 12:
            print(f"  ... 共 {len(rejects)} 条")

    if reviews:
        print(f"\n[队列] 需语义层判定（规则无法断言，AI 逐条 read 后决定）:")
        for it in reviews[:15]:
            print(f"  [{it['page_index']:>3}] {it['title'][:24]:<24} {it['industry'][:10]:<10} <- {it['rule_reason']}")
        if len(reviews) > 15:
            print(f"  ... 共 {len(reviews)} 条")

    if passes:
        print(f"\n[队列] 规则命中核心方向（PASS，优先 read）:")
        for it in passes[:15]:
            print(f"  [{it['page_index']:>3}] {it['title'][:24]:<24} {it['industry'][:10]:<10} <- {it['rule_reason']}")
        if len(passes) > 15:
            print(f"  ... 共 {len(passes)} 条")



    _cand = sorted([int(it["page_index"]) for it in (passes + reviews)], key=lambda x: x)
    if _cand:
        print(f"\n[队列] ★ 下一步: python serial_loop.py --step read --index {_cand[0]}"
              f"（可投 {len(_cand)} 条: {','.join(str(i) for i in _cand[:15])}）")
    else:
        print(f"\n[队列] ⚠ 本页无候选，直接换关键词: python serial_loop.py --step evolve")
    return True











def _dom_cards():

    try:
        from scripts.webbridge_client import extract_jobs as _ej
        return _ej() or []
    except Exception as e:
        print(f"[对齐] 警告: 当前页面快照失败({e})，跳过对齐校验")
        return []


def _window_page_tag():

    try:
        ps = load_page_state() or {}
        return str(ps.get("page_type") or ""), str(ps.get("current_keyword") or "")
    except Exception:
        return "", ""


def _jobid_overlap(live_ids, window_ids):

    _a = {str(x) for x in (live_ids or []) if x}
    _b = {str(x) for x in (window_ids or []) if x}
    if not _a or not _b:
        return None
    return round(len(_a & _b) / float(min(len(_a), len(_b))), 4)


def _probe_tab_readonly():

    try:
        target = get_target_tab(SESSION)
    except Exception:
        target = ""
    if not target:
        return True, ""
    try:
        cur = current_url(SESSION)
    except Exception:
        cur = ""
    if not cur:
        return True, cur
    try:
        ok = bool(same_page(cur, target))
    except Exception:
        ok = True
    return ok, cur


def probe_page_state(quiet=False, persist=True):











    from scripts.webbridge_client import probe_scroll_metrics as _psm

    live = _psm() or {}
    tab_ok, cur_url = _probe_tab_readonly()

    window = _window_load() or {}
    window_ids = [str((j or {}).get("jobId") or "") for j in (window.get("jobs") or [])]
    live_ids = [str(x) for x in (live.get("job_ids") or []) if x]
    overlap = _jobid_overlap(live_ids, window_ids)

    try:
        pg = load_serial_progress() or {}
    except Exception:
        pg = {}
    try:
        st = get_state() or {}
    except Exception:
        st = {}
    try:
        cur_type, cur_kw = _window_page_tag()
    except Exception:
        cur_type, cur_kw = "", ""

    pool_target = int(st.get("pool_target", RECOMMEND_POOL_TARGET) or RECOMMEND_POOL_TARGET)
    disk_cards = int(window.get("total_cards") or 0) or int(st.get("total_cards") or 0)
    win_epoch = str(window.get("queue_epoch") or "")
    q_epoch = str(pg.get("queue_epoch") or "")
    epoch_ok = bool(win_epoch) and win_epoch == q_epoch
    queue_stale = bool(window.get("queue_stale"))

    scroll_y = int(live.get("scrollY") or 0)
    max_scroll = int(live.get("max_scroll") or 0)
    ratio = float(live.get("scroll_ratio") or 0)
    dom_cards = int(live.get("dom_cards") or 0)
    bottom_gap = max(0, max_scroll - scroll_y)

    result = {
        "probed_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "verdict": "PARTIAL",
        "advice": "",
        "reason": "",
        "tab_ok": tab_ok,
        "url": str(live.get("href") or cur_url or ""),
        "live": {
            "scrollY": scroll_y,
            "max_scroll": max_scroll,
            "bottom_gap": bottom_gap,
            "scroll_ratio": round(ratio, 3),
            "dom_cards": dom_cards,
            "live_job_ids": len(live_ids),
            "first_job_id": str(live.get("first_job_id") or ""),
            "has_end_marker": bool(live.get("has_end_marker")),
            "probe_ok": bool(live.get("ok")),
        },
        "disk": {
            "window_cards": int(window.get("total_cards") or 0),
            "state_cards": int(st.get("total_cards") or 0),
            "pool_target": pool_target,
            "queue_epoch": win_epoch,
            "progress_epoch": q_epoch,
            "epoch_ok": epoch_ok,
            "queue_stale": queue_stale,
            "queue_stale_reason": str(window.get("queue_stale_reason") or ""),
            "page_type": str(window.get("page_type") or ""),
            "keyword": str(window.get("keyword") or ""),
            "current_index": int(pg.get("current_index") or 0),
            "total": int(pg.get("total") or 0),
            "batch_state_exhausted": bool(st.get("exhausted")),
            "batch_state_exhaust_reason": str(st.get("exhaust_reason") or ""),
        },
        "current_page": {"page_type": cur_type, "keyword": cur_kw},
        "overlap_ratio": overlap,
        "overlap_note": ("无旧队列可比" if overlap is None
                         else f"现场 jobId 与旧队列重合 {int(round(overlap * 100))}%"),
    }

    def _set(verdict, advice, reason):
        result["verdict"] = verdict
        result["advice"] = advice
        result["reason"] = reason

    _live_href = str(live.get("href") or "")
    _live_kw = ""
    _live_type = "recommend"
    try:
        from urllib.parse import urlparse as _up, parse_qs as _pq
        _q = _pq(_up(_live_href).query or "")
        for _k in ("query", "keyword", "kw"):
            if _q.get(_k):
                _live_kw = str(_q[_k][0]).strip()
                break
        if _live_kw or "/web/geek/search" in _live_href:
            _live_type = "search"
    except Exception:
        pass
    result["current_page"] = {"page_type": _live_type, "keyword": _live_kw,
                              "source": "live_url", "recorded": {"page_type": cur_type,
                                                                 "keyword": cur_kw}}

    if not live.get("ok"):
        _set("HALT_LIVE_UNREADABLE", "stop",
             f"现场探测失败: {live.get('err') or '无返回'}")
    elif not live.get("is_jobs_page"):
        _set("MOVED", "invalidate-and-reload",
             f"当前页不是岗位列表页: {_live_href[:80]}")
    elif not tab_ok:
        _set("HALT_TAB_DRIFT", "stop", "活动标签页不是本轮登记的目标页")
    elif dom_cards <= 0:
        _set("HALT_NO_CARDS", "stop", "页面上没有任何岗位卡片（未加载完成或掉登录）")
    else:
        _moved_why = ""
        win_type = str(window.get("page_type") or "")
        win_kw = str(window.get("keyword") or "")
        _at_top = (scroll_y < PROBE_TOP_FRESH) or (ratio <= PROBE_FRESH_RATIO)


        _win_ids_set = {str(x) for x in window_ids if x}
        _live_ids_set = {str(x) for x in live_ids if x}
        if _win_ids_set:
            _win_cover = round(len(_win_ids_set & _live_ids_set)
                               / float(len(_win_ids_set)), 4)
        else:
            _win_cover = 0.0
        _queue_intact = (disk_cards >= pool_target and epoch_ok
                         and not queue_stale
                         and (_win_cover >= 0.95
                              or (dom_cards >= max(30, int(pool_target * 0.5))
                                  and overlap is not None
                                  and overlap >= PROBE_OVERLAP_OK)))
        if _live_kw and win_kw and _live_kw != win_kw:
            _moved_why = f"关键词已变化「{win_kw}」→「{_live_kw}」"
        elif _live_type != "search" and win_kw and win_type == "search":
            _moved_why = f"已从搜索词「{win_kw}」切回推荐页"
        elif win_type and _live_type != win_type:
            _moved_why = f"页面类型已变化 {win_type}→{_live_type}"
        elif (not _at_top and overlap is not None
              and overlap < PROBE_OVERLAP_MOVED):
            _moved_why = f"现场卡片与旧队列几乎无交集（重合 {int(overlap * 100)}%）"
        elif not _at_top and queue_stale:
            _moved_why = f"旧队列已标记作废({window.get('queue_stale_reason') or '页面已重置'})"

        if _moved_why:
            if ratio >= PROBE_DEEP_RATIO:
                _set("MOVED_DEEP", "manual-reload",
                     _moved_why + f"；且页面已滚到 {int(ratio * 100)}%，"
                     f"距底只剩 {max_scroll - scroll_y}px，"
                     f"本机现有 {disk_cards}/{pool_target} 条随旧队列一同作废，"
                     f"从当前位置往下滚补不满 450（上面的卡片已滚过、取不回来了）")
            else:
                _set("MOVED", "invalidate-and-reload", _moved_why)
        elif _at_top and _queue_intact:
            _set("READY", "resume",
                 f"页面停在顶部附近(top={scroll_y}/{max_scroll})，但本机窗口 "
                 f"{disk_cards}/{pool_target} 个仍被现场完整覆盖"
                 f"（重合 {int(round(_win_cover * 100))}%、队列同代），"
                 f"判定为读详情/投递后的临时回顶（如切回列表、投完复位），"
                 f"卡片一张没丢，可直接续投断点")
        elif _at_top:
            _set("FRESH", "reload-450",
                 f"页面停在顶部附近(top={scroll_y}/{max_scroll}, "
                 f"滚动比例 {int(ratio * 100)}%)，判定为新开/刷新后未滚动")
        elif (ratio >= PROBE_READY_RATIO and bottom_gap <= PROBE_READY_TOP
              and disk_cards >= pool_target and epoch_ok
              and (overlap is None or overlap >= PROBE_OVERLAP_OK)):
            _set("READY", "resume",
                 f"页面已滚至底部(top={scroll_y}/{max_scroll})，"
                 f"旧窗口 {disk_cards}/{pool_target} 个已满且队列同代"
                 + ("" if overlap is None else f"（重合 {int(overlap * 100)}%）"))
        elif (ratio >= PROBE_READY_RATIO and bottom_gap <= PROBE_READY_TOP
              and not window_ids):
            _set("READY_NO_QUEUE", "build-queue",
                 f"页面已滚至底部(top={scroll_y}/{max_scroll})，但没有可用旧队列，需重建队列")
        else:
            _need = max(0, pool_target - disk_cards)
            _set("PARTIAL", "continue-scroll",
                 f"页面已滚到中间(top={scroll_y}/{max_scroll}, 滚动比例 {int(ratio * 100)}%)，"
                 f"旧窗口 {disk_cards}/{pool_target}，还差约 {_need} 个")

    result["stale_exhaust_ignored"] = bool(
        result["disk"]["batch_state_exhausted"]
        and result["verdict"] in ("FRESH", "PARTIAL", "MOVED"))
    if result["stale_exhaust_ignored"]:
        result["reason"] += "；磁盘上的 exhausted 标记是过期快照，已忽略"

    if persist:
        try:
            atomic_dump_json(PAGE_PROBE, result, indent=2)
        except Exception as e:
            print(f"[探测] 警告: page_probe.json 写入失败 {e}")

    if not quiet:
        _print_probe_block(result)
    return result


_VERDICT_LABEL = {
    "FRESH": "新开未滚",
    "PARTIAL": "滚到一半",
    "READY": "已滚满可续投",
    "READY_NO_QUEUE": "已滚满但无队列",
    "MOVED": "换页/换词/重排作废",
    "MOVED_DEEP": "已滚过但本机没数据（需人工重置）",
    "HALT_TAB_DRIFT": "停机: 标签页漂移",
    "HALT_NO_CARDS": "停机: 无岗位卡片",
    "HALT_LIVE_UNREADABLE": "停机: 现场不可读",
}

_VERDICT_ADVICE = {
    "FRESH": "必须重滚 450：python serial_loop.py --step next-batch",
    "PARTIAL": "继续补滚到 450（不要重建队列）：python serial_loop.py --step next-batch",
    "READY": "直接续投断点，不要重滚：python serial_loop.py --step read --index N",
    "READY_NO_QUEUE": "页面已到底但无队列：python serial_loop.py --step build-queue",
    "MOVED": "旧队列作废后重滚 450：--step next-batch → --step build-queue",
    "MOVED_DEEP": "人工把推荐页刷新回顶部后重滚 450：--step next-batch（脚本不自行刷新页面）",
    "HALT_TAB_DRIFT": "先 --step doctor --tabs 查标签页，再 --step init 重建目标页",
    "HALT_NO_CARDS": "确认已登录且推荐页正常加载，再重试",
    "HALT_LIVE_UNREADABLE": "确认 WebBridge 可达（python env_check.py）后重试",
}


def _print_probe_block(p):
    _v = str(p.get("verdict") or "?")
    _live = p.get("live") or {}
    _disk = p.get("disk") or {}
    print(f"\n[探测] ══════ 页面现场状态 ══════")
    print(f"[探测] 结论: {_v}（{_VERDICT_LABEL.get(_v, '未知')}）")
    print(f"[探测] 现场: url={str(p.get('url') or '')[:80]}")
    print(f"[探测]      滚动 top={_live.get('scrollY')}/{_live.get('max_scroll')}"
          f"（{int(float(_live.get('scroll_ratio') or 0) * 100)}%）, "
          f"距底 {_live.get('bottom_gap')}px, DOM 卡片 {_live.get('dom_cards')} 张, "
          f"可识别 jobId {_live.get('live_job_ids')} 个")
    print(f"[探测] 台账: 窗口 {_disk.get('window_cards')}/{_disk.get('pool_target')} 个, "
          f"队列代际{'一致' if _disk.get('epoch_ok') else '不一致/缺失'}, "
          f"已作废={'是' if _disk.get('queue_stale') else '否'}")
    _ov = p.get("overlap_ratio")
    print(f"[探测] 重合: {'无法比较' if _ov is None else str(int(round(float(_ov) * 100))) + '%'}")
    if p.get("reason"):
        print(f"[探测] 依据: {p.get('reason')}")
    if _disk.get("batch_state_exhausted"):
        _tag = "（已忽略，过期快照）" if p.get("stale_exhaust_ignored") else "（现场一致）"
        print(f"[探测] exhausted 快照: {_disk.get('batch_state_exhaust_reason') or '?'}{_tag}")
    print(f"[探测] ★ 处置: {_VERDICT_ADVICE.get(_v, '人工确认后继续')}")


def _probe_gate(step_name, strict=False, quiet=False, persist=True):

    try:
        p = probe_page_state(quiet=quiet, persist=persist)
    except Exception as e:
        print(f"[探测] ⚠ {step_name} 现场探测异常，跳过门禁: {e}")
        return True, {}
    _v = str(p.get("verdict") or "")
    if _v.startswith("HALT_"):
        print(f"[{step_name}] ⛔ 现场不可用（{_v}）: {p.get('reason') or ''}")
        print(f"[{step_name}]   本步骤不做任何变更")
        return False, p
    if strict and _v.startswith("MOVED"):
        print(f"[{step_name}] ⛔ 页面与旧队列不再是同一批岗位（{p.get('reason') or ''}）")
        print(f"[{step_name}]   索引会错位，本步骤不做任何读取")
        print(f"[{step_name}] ★ 处置: {_VERDICT_ADVICE.get(_v, '重建队列后再读')}")
        return False, p
    return True, p








def _load_serial_results():

    try:
        _d = atomic_load_json(SERIAL_PROGRESS, default={}, label="serial_progress") or {}
        _r = _d.get('results')
        return _r if isinstance(_r, list) else []
    except Exception:
        return []


def _result_status_map():

    by_id, by_idx = {}, {}
    for _r in _load_serial_results():
        if not isinstance(_r, dict):
            continue
        _st = str(_r.get('deliver_status') or '')
        _j = str(_r.get('jobId') or '').strip()
        if _j:
            by_id[_j] = _st
        try:
            by_idx[int(_r.get('index'))] = _st
        except (TypeError, ValueError):
            pass
    return by_id, by_idx



_ORPHAN_STATUSES = ('', 'unknown', 'failed', 'comm_limit', 'profile_mismatch', 'selector_broken')


def collect_orphan_jobs():

    by_id, by_idx = _result_status_map()
    out = []
    if not os.path.isdir(DECISION_DIR):
        return out
    for _fn in sorted(os.listdir(DECISION_DIR)):
        if not (_fn.startswith('decision_') and _fn.endswith('.json')):
            continue
        try:
            _idx = int(_fn[len('decision_'):-len('.json')])
        except ValueError:
            continue
        try:
            with open(os.path.join(DECISION_DIR, _fn), 'r', encoding='utf-8-sig') as _f:
                _d = json.load(_f) or {}
        except Exception:
            continue
        if not isinstance(_d, dict) or str(_d.get('decision') or '').upper() != 'APPROVE':
            continue
        _jid = str(_d.get('jobId') or '').strip()
        _st = by_id.get(_jid, '') if _jid else by_idx.get(_idx, '')
        if _st not in _ORPHAN_STATUSES:
            continue
        out.append({'index': _idx, 'jobId': _jid, 'status': _st or '(无投递记录)',
                    'decided_at': str(_d.get('decided_at') or ''),
                    'reason': str(_d.get('reason') or '')})
    return out


def _window_jobs():
    try:
        _win = atomic_load_json(PAGE_WINDOW, default={}, label='page_window') or {}
    except Exception:
        _win = {}
    _jobs = _win.get('jobs') or []
    return [j for j in _jobs if isinstance(j, dict)], _win


def locate_job_in_queue(job_id):




    _jid = str(job_id or '').strip()
    if not _jid:
        return 0, {}
    try:
        _q = load_jobs() or []
    except Exception:
        _q = []
    for _i, _j in enumerate(_q, 1):
        if isinstance(_j, dict) and str(_j.get('jobId') or '').strip() == _jid:
            return _i, _j
    _wj, _ = _window_jobs()
    for _i, _j in enumerate(_wj, 1):
        if str(_j.get('jobId') or '').strip() == _jid:
            return _i, _j
    return 0, {}


def step_orphan_scan():

    print("[孤儿] 扫描 decisions/ 与 serial_progress.results ...")
    _orphans = collect_orphan_jobs()
    _wj, _win = _window_jobs()
    if not _orphans:
        print("[孤儿] ✓ 未发现孤儿岗位（APPROVE 均已投递成功或已跳过）")
        return True
    print(f"[孤儿] 共 {len(_orphans)} 条已批未投成功：")
    _hittable = 0
    for _o in _orphans:
        _i2, _j2 = locate_job_in_queue(_o['jobId'])
        if _i2:
            _hittable += 1
            _pos = f"当前队列第 {_i2} 条({_j2.get('title') or ''})"
        else:
            _pos = "不在当前队列（页面已重置/换词）"
        print(f"[孤儿]   原索引 {_o['index']} | {_o['jobId'] or '(无 jobId)'} | "
              f"投递状态 {_o['status']} | 决策于 {_o['decided_at'] or '-'} | {_pos}")
    print(f"[孤儿] 其中 {_hittable} 条可按 jobId 在当前队列重新定位")
    print(f"[孤儿] 当前队列 {len(_wj)} 条（queue_epoch={_win.get('queue_epoch') or '-'}，"
          f"作废={'是' if _win.get('queue_stale') else '否'}）")
    print("[孤儿] ★ 补投流程（每步校验 jobId，不会错投）:")
    print("[孤儿]   python serial_loop.py --step rebind --job-id <jobId>")
    print("[孤儿]   python serial_loop.py --step read --index <新索引>")
    print("[孤儿]   python serial_loop.py --step write-decision --index <新索引> "
          "--decision APPROVE --reason \"...\" --job-id <jobId>")
    print("[孤儿]   python serial_loop.py --step decide --index <新索引>")
    print("[孤儿]   不在当前队列时: 先 --step next-batch 把池子滚回原位，再 rebind")
    return True


def step_rebind(job_id, index=0):

    _jid = str(job_id or '').strip()
    if not _jid and index > 0:
        try:
            _qj = load_jobs() or []
        except Exception:
            _qj = []
        if 1 <= index <= len(_qj):
            _jid = str((_qj[index - 1] or {}).get('jobId') or '').strip()
    if not _jid:
        print("ERROR: 需要 --job-id（或 --index 反查 jobId）")
        return False
    _i2, _j2 = locate_job_in_queue(_jid)
    if not _i2:
        _wj, _win = _window_jobs()
        print(f"[补投] ✗ jobId {_jid} 不在当前队列（{len(_wj)} 条，"
              f"queue_epoch={_win.get('queue_epoch') or '-'}，"
              f"作废={'是' if _win.get('queue_stale') else '否'}）")
        print("[补投]   页面重置后旧索引必然错位，不能按原索引重投")
        print("[补投] ★ 处置: --step next-batch 把推荐池滚回原位 → --step build-queue → 再 rebind")
        print("[补投] ★ 岗位已不在页面任何位置时: 不要硬投，--step orphan-scan 记录后继续投其他岗位")
        return False
    print(f"[补投] ✓ 当前队列定位: 第 {_i2} 条 | {_j2.get('title') or ''} | "
          f"{_j2.get('company') or ''} | {_j2.get('salary') or ''} | jobId 校验一致")
    print("[补投] ★ 下一步（顺序执行）:")
    print(f"[补投]   python serial_loop.py --step read --index {_i2}")
    print(f"[补投]   python serial_loop.py --step write-decision --index {_i2} "
          f"--decision APPROVE --reason \"<JD 语义依据>\" --job-id {_jid}")
    print(f"[补投]   python serial_loop.py --step decide --index {_i2}")
    return True


def step_probe():

    print("[探测] 断点续投现场探测（只读：不滚动、不刷新、不点击）")
    if not health_check():
        print("ERROR: WebBridge 不可达")
        print("[探测] ★ 请先启动 WebBridge 并打开 BOSS 推荐/搜索页")
        return False

    p = probe_page_state()
    _v = str(p.get("verdict") or "")

    print("\n[探测] 磁盘快照 vs 现场:")
    _d = p.get("disk") or {}
    print(f"[探测]   磁盘: 窗口 {_d.get('window_cards')}/{_d.get('pool_target')} 个"
          f"，断点 {_d.get('current_index')}/{_d.get('total')}"
          f"，队列代际 {'一致' if _d.get('epoch_ok') else '不一致/缺失'}")
    if _d.get("batch_state_exhausted"):
        _etag = "（过期快照）" if p.get("stale_exhaust_ignored") else ""
        print(f"[探测]   磁盘 exhausted={_d.get('batch_state_exhaust_reason') or '?'}{_etag}")

    if _v == "READY":
        _idx = int(_d.get("current_index") or 0) + 1
        _tot = int(_d.get("total") or 0)
        print(f"\n[探测] ★ 可直接续投，不需要重滚 450")
        if _idx > _tot:
            print("[探测]   队列已到末尾: python serial_loop.py --step build-queue")
        else:
            print(f"[探测]   下一条: python serial_loop.py --step read --index {_idx}")
    elif _v == "PARTIAL":
        print("\n[探测] ★ 继续补滚，不要重建队列: python serial_loop.py --step next-batch")
    elif _v == "FRESH":
        print("\n[探测] ★ 页面是新开的，必须重滚 450: python serial_loop.py --step next-batch")
    elif _v == "MOVED":
        print("\n[探测] ★ 旧队列作废，重滚 450: --step next-batch → --step build-queue")
    elif _v.startswith("HALT_"):
        print(f"\n[探测] ⛔ 现场不可用，先修现场再投递: {p.get('reason') or ''}")

    print(f"\n[探测] 详细结果已写入: {PAGE_PROBE}")
    return not _v.startswith("HALT_")


def _window_matches_page(window):









    if not window or not window.get("jobs"):
        return False, "窗口为空"
    cur_type, cur_kw = _window_page_tag()
    win_type = str(window.get("page_type") or "")
    win_kw = str(window.get("keyword") or "")
    if win_type and cur_type and win_type != cur_type:
        return False, f"页面类型已变化 {win_type}→{cur_type}"
    if win_kw and win_kw != cur_kw:
        return False, f"关键词已变化「{win_kw}」→「{cur_kw or '(空)'}」"
    dom = _dom_cards()
    if not dom:
        return True, ""

    win_ids = [str((j or {}).get("jobId") or "") for j in window["jobs"]]
    dom_ids = [str((c or {}).get("jobId") or "") for c in dom]
    ov = _jobid_overlap(dom_ids, win_ids)
    if ov is not None and ov < PROBE_OVERLAP_OK:
        _win_first = str((window["jobs"][0] or {}).get("jobId") or "")
        _dom_first = str((dom[0] or {}).get("jobId") or "")
        return False, (f"页面与队列重合率过低 {int(round(ov * 100))}%"
                       f"（首卡 {_win_first[:10]}→{_dom_first[:10]}）")
    return True, ""


def _queue_epoch_new():

    try:
        import uuid
        return time.strftime("%Y%m%d%H%M%S") + "-" + uuid.uuid4().hex[:8]
    except Exception:
        return time.strftime("%Y%m%d%H%M%S") + "-" + str(int(time.time() * 1000) % 1000000)


def _window_load():
    try:
        if os.path.exists(PAGE_WINDOW):
            with open(PAGE_WINDOW, "r", encoding="utf-8-sig") as f:
                return json.load(f) or {}
    except Exception:
        pass
    return {}


def _window_save(win):
    try:
        atomic_dump_json(PAGE_WINDOW, win, indent=2)
        return True
    except Exception as e:
        print(f"[队列] 窗口回写失败: {e}")
        return False


def stamp_queue_epoch(epoch=None, note=""):

    win = _window_load()
    if not win or not win.get("jobs"):
        return ""
    epoch = epoch or str(win.get("queue_epoch") or "") or _queue_epoch_new()
    win["queue_epoch"] = epoch
    win["queue_epoch_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    win.pop("queue_stale", None)
    win.pop("queue_stale_reason", None)
    win.pop("queue_stale_at", None)
    if note:
        win["queue_epoch_note"] = note
    _window_save(win)
    try:
        pg = load_serial_progress() or {}
        pg["queue_epoch"] = epoch
        save_serial_progress(pg)
    except Exception:
        pass
    return epoch


def invalidate_queue(reason):

    win = _window_load()
    if win:
        win["queue_stale"] = True
        win["queue_stale_reason"] = str(reason or "")
        win["queue_stale_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        _window_save(win)
    try:
        pg = load_serial_progress() or {}
        pg["queue_epoch"] = ""
        save_serial_progress(pg)
    except Exception:
        pass
    print(f"[队列] ✗ 旧队列已作废: {reason}")
    print("[队列] ★ 先 --step next-batch 恢复页面滚动, 再 --step build-queue 重建队列后才允许 read")


def _queue_epoch_ok(auto_invalidate=True):

    win = _window_load()
    if not win or not win.get("jobs"):
        return True, ""
    if win.get("queue_stale"):
        return False, f"队列已作废({win.get('queue_stale_reason') or '页面已重置'})"
    win_epoch = str(win.get("queue_epoch") or "")
    try:
        pg = load_serial_progress() or {}
    except Exception:
        pg = {}
    q_epoch = str(pg.get("queue_epoch") or "")
    if win_epoch and q_epoch and win_epoch != q_epoch:
        return False, f"队列代际不一致(队列 {q_epoch} ≠ 页面 {win_epoch})"
    matched, why = _window_matches_page(win)
    if not matched:
        if auto_invalidate:
            invalidate_queue(why)
        return False, f"页面与队列不匹配: {why}"
    return True, ""


def _sync_queue_positions(jobs):

    try:
        atomic_dump_json(JD_TO_READ, jobs, indent=2)

        _old_meta = {}
        try:
            if os.path.exists(PAGE_WINDOW):
                with open(PAGE_WINDOW, "r", encoding="utf-8-sig") as _f:
                    _old = json.load(_f) or {}
                for _k in ("page_type", "keyword", "first_job_id",
                           "queue_epoch", "queue_epoch_at", "queue_epoch_note",
                           "queue_stale", "queue_stale_reason", "queue_stale_at"):
                    if _old.get(_k):
                        _old_meta[_k] = _old.get(_k)
        except Exception:
            _old_meta = {}
        win = {"total_cards": len(jobs),
               "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
               **_old_meta,
               "jobs": [{k: j.get(k, "") for k in
                         ("page_index", "jobId", "title", "salary", "company", "industry", "city")}
                        for j in jobs]}
        atomic_dump_json(PAGE_WINDOW, win, indent=2)
    except Exception as e:
        print(f"[对齐] 警告: 队列回写失败 {e}")






_DEFAULT_TAB_SELF_HEAL = {"enabled": True}


def _tab_self_heal_config():





    cfg = dict(_DEFAULT_TAB_SELF_HEAL)
    try:
        from scripts.profile_loader import get_profile
        prof = get_profile() or {}
        sect = prof.get('tab_self_heal') if isinstance(prof, dict) else None
        if isinstance(sect, dict) and sect.get('enabled') is not None:
            cfg['enabled'] = bool(sect.get('enabled'))
    except Exception:
        pass
    return cfg


def _rebind_target_tab(target, session=SESSION):




    try:
        from scripts.webbridge_client import (list_zhipin_tabs, _tab_url,
                                              api as _api, navigate as _nav)
    except Exception:
        return ""

    try:
        for t in (list_zhipin_tabs(session) or []):
            if same_page(_tab_url(t), target):
                try:
                    _api("find_tab", {"url": _tab_url(t)}, session=session, timeout=5)
                except Exception:
                    pass
                time.sleep(0.8)
                loc = current_url(session)
                if same_page(loc, target):
                    return loc
    except Exception:
        pass

    try:
        r = _nav(target, wait_range=(5, 7), session=session)
        if isinstance(r, dict) and r.get("ok"):
            time.sleep(1.0)
            loc = current_url(session)
            if same_page(loc, target):
                return loc
    except Exception:
        pass
    return ""


def ensure_target_tab_or_halt(session=SESSION):





    target = get_target_tab(session)
    if not target:
        return True, ""
    cur = current_url(session)
    if same_page(cur, target):
        return True, ""



    if _tab_self_heal_config().get('enabled'):
        _healed = _rebind_target_tab(target, session=session)
        if _healed:
            print(f"[分批] ⚠ 活动页漂移(tab_drift)，已自愈回目标页: {_healed}")
            return True, ""

    try:
        ok_tab, _tid, url2, _detail = ensure_active_tab_ex(
            session=session, expect_url=target, cleanup=True, record_target=False)
        if ok_tab and same_page(url2, target):
            print("[分批] ⚠ 检测到多余 BOSS 标签页, 已清理并切回本轮目标页")
            return True, ""
    except Exception:
        pass


    try:
        _now = get_target_tab(session)
        if _now and not same_page(_now, target):
            set_target_tab(target, session=session, record_target=True)
            print(f"[分批] ⚠ 台账目标页曾被改写到 {_now}，已还原为 {target}")
    except Exception:
        pass
    return False, "tab_drift"


def _grab_evidence_shot(job_id):






    try:
        from scripts.webbridge_client import WebBridge
    except Exception as _e:
        print(f"[留证] 截图能力不可用: {_e}")
        return ""
    try:
        _dir = os.path.join(WORK_DIR, "evidence")
        os.makedirs(_dir, exist_ok=True)


        _jid = "".join(ch for ch in str(job_id or "") if ch.isalnum() or ch in "-_")[:24]
        _name = "deliver_{0}_{1}.png".format(
            time.strftime("%Y%m%d_%H%M%S"), _jid or "nojob")
        _path = os.path.join(_dir, _name)
        _r = WebBridge().screenshot(_path) or {}
        if not _r.get("ok", True):
            print(f"[留证] 截图未成功: {_r.get('error', '')}")
            return ""
        print(f"[留证] 现场截图已保存: {_path}")
        return _path
    except Exception as _e:
        print(f"[留证] 截图异常: {_e}")
        return ""


def _scroll_card_into_view(job_id):






    if not job_id:
        return False
    try:
        from scripts.webbridge_client import JOB_CARD_SELECTOR as _sel
        _sels = [x.strip() for x in _sel.split(",") if x.strip()]
        _r = evaluate("""
        (function(){
            var jid = %s;
            var sels = %s;
            var el = null;
            for (var i = 0; i < sels.length && !el; i++) {
                var list = document.querySelectorAll(sels[i]);
                for (var j = 0; j < list.length; j++) {
                    var c = list[j];
                    var a = c.querySelector('a[href*="job_detail"]');
                    var href = a ? (a.getAttribute('href') || '') : '';
                    var did = c.getAttribute('data-jobid') || c.getAttribute('data-job-id')
                              || c.getAttribute('data-encrypt-job-id') || '';
                    if ((href && href.indexOf(jid) >= 0) || did === jid) { el = c; break; }
                }
            }
            var total = document.querySelectorAll(sels.join(',')).length;
            if (!el) { return JSON.stringify({found:false, cards: total}); }
            el.scrollIntoView({block:'center'});
            return JSON.stringify({found:true, cards: total});
        })()
        """ % (json.dumps(str(job_id)), json.dumps(_sels)))
        _d = json.loads(_r or "{}")
        if _d.get("found"):
            print(f"[自愈] 已滚动定位卡片 jobId={job_id}（页面卡片 {_d.get('cards')} 张）")
            return True
        print(f"[自愈] 页面内没有该 jobId 的卡片（当前卡片 {_d.get('cards')} 张）")
        return False
    except Exception as _e:
        print(f"[自愈] 滚动定位失败: {_e}")
        return False


def _rebuild_window_and_align(jobs, index):





    try:
        build_page_window()
    except Exception as _e:
        print(f"[自愈] 重建窗口失败: {_e}")
        return False
    try:
        _ok, _note = align_queue_index(jobs, index)
        if _note:
            print(f"[自愈] {_note}")
        return bool(_ok)
    except Exception as _e:
        print(f"[自愈] 重定位失败: {_e}")
        return False


def _refresh_window_after_deliver():





    try:
        dom = _dom_cards()
        if not dom:
            return False
        if not os.path.exists(PAGE_WINDOW):
            return False
        with open(PAGE_WINDOW, "r", encoding="utf-8-sig") as _f:
            win = json.load(_f) or {}
        if not win.get("jobs"):
            return False
        known = {str(j.get("jobId") or "") for j in win["jobs"]}
        added = 0
        for pos, c in enumerate(dom, start=1):
            cid = str(c.get("jobId") or "")
            if not cid or cid in known:
                continue
            win["jobs"].append({
                "page_index": pos, "jobId": cid,
                "title": c.get("title", ""), "salary": c.get("salary", ""),
                "company": c.get("company", ""), "industry": c.get("industry", ""),
                "city": c.get("city", ""),
            })
            known.add(cid)
            added += 1
        win["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        atomic_dump_json(PAGE_WINDOW, win, indent=2)
        if added:
            print(f"[窗口] 投递后已刷新 page_window：追加 {added} 个新 jobId")
        return True
    except Exception as _e:
        print(f"[窗口] 刷新失败: {_e}")
        return False


def _active_tab_id(session=SESSION):

    try:
        from scripts.webbridge_client import list_zhipin_tabs, _tab_url, _tab_id
        cur = current_url(session) or ""
        for t in (list_zhipin_tabs(session) or []):
            if t.get("_borrowed"):
                continue
            if same_page(_tab_url(t), cur):
                return _tab_id(t)
    except Exception:
        pass
    return ""


def _settle_after_deliver(status="", detail=""):





    target = get_target_tab()
    if not target:
        return True

    before = int((_window_load() or {}).get("total_cards") or 0)
    cur = current_url() or ""
    drifted = not same_page(cur, target)
    if drifted:
        print(f"[归位] ⚠ 投递后活动页已漂移: {cur[:70] or '(空)'}")
        print(f"[归位] ★ 目标页: {target}")

    healed = _rebind_target_tab(target)
    if not healed:
        print("[归位] ✗ 投递后未能自动回到推荐页")
        return False

    tid = _active_tab_id()
    try:
        set_target_tab(target, tab_id=tid or None)
    except Exception:
        pass
    try:
        from scripts.webbridge_client import close_extra_zhipin_tabs
        closed, failed, left = close_extra_zhipin_tabs(keep_tab_id=tid, keep_url=target)
        if closed:
            print(f"[归位] 已关闭多余标签页 {len(closed)} 个（含聊天页），保留推荐页 tab={(tid or '?')[:8]}")
    except Exception as _ce:
        print(f"[归位] ⚠ 清理多余标签页异常({type(_ce).__name__})，继续")

    if drifted:
        print(f"[归位] ✓ 已切回推荐页并重绑 tabId={(tid or '(未知)')[:8]}")

    if before > 0:
        try:
            now_cards = len(_dom_cards() or [])
        except Exception:
            now_cards = 0
        if now_cards and now_cards < max(15, int(before * 0.5)):
            invalidate_queue(f"投递后页面被重置(卡片 {before}→{now_cards})")
            return True

    if not (_window_load() or {}).get("queue_stale"):
        try:
            _refresh_window_after_deliver()
        except Exception:
            pass
    return True


def align_queue_index(jobs, index):








    if index < 1 or index > len(jobs):
        return True, ""
    cur = jobs[index - 1]
    jid = cur.get("jobId", "")
    cards = _dom_cards()
    if not cards:
        return True, ""
    ids = [c.get("jobId", "") for c in cards]
    if jid and jid in ids:
        pos = ids.index(jid) + 1
        if cur.get("page_index") != pos:
            cur["page_index"] = pos
            cur["page_order"] = pos - 1
            _sync_queue_positions(jobs)
            return True, f"索引校正: 第 {index} 条实位于页面第 {pos} 卡，队列已重写"
        return True, ""
    title = (cur.get("title") or "").strip()
    company = (cur.get("company") or "").strip()
    for pos, c in enumerate(cards, start=1):
        if title and (c.get("title") or "").strip() == title and \
           (not company or (c.get("company") or "").strip() == company):
            cur["jobId"] = c.get("jobId", "")
            cur["page_index"] = pos
            cur["page_order"] = pos - 1
            if not cur.get("salary"):
                cur["salary"] = c.get("salary", "")
            if not cur.get("city"):
                cur["city"] = c.get("city", "")
            _sync_queue_positions(jobs)
            return True, f"★ 漂移重定位: 「{title[:16]}」jobId 已回填为当前第 {pos} 卡"
    cur["stale"] = True
    return False, f"★ 岗位失联: 「{title[:16]}」不在当前页面（已被剔除/重排），跳过不猜测"


def _write_auto_skip_current_jd(index, job, kind, reason):







    job = job or {}
    _payload = {
        'index': index,
        'jobId': str(job.get('jobId') or ''),
        'title': job.get('title', ''),
        'company': job.get('company', ''),
        'salary': job.get('salary', ''),
        'page_order': job.get('page_order', '?'),
        'jd_text': '',
        'auto_skip': {'kind': str(kind or ''), 'reason': str(reason or '')},
        'skip_ts': time.time(),
    }
    try:
        atomic_dump_json(os.path.join(WORK_DIR, "current_jd_{0}.json".format(index)),
                         _payload, indent=2)
        return True
    except Exception as e:
        print(f"[串行] ⚠ 占位快照落盘失败(current_jd_{0}.json): {e}".format(index))
        return False


AUTO_SKIP_SKIP_KIND = 'auto_skip'


def _consume_auto_skip_decision(index):










    try:
        if os.path.exists(DECISION_FILE):
            _safe_clear(DECISION_FILE)
    except Exception:
        pass


def _record_auto_skip_in_progress(index, job, kind, reason):











    job = job if isinstance(job, dict) else {}
    _now = time.strftime('%Y-%m-%d %H:%M:%S')
    _idx_int = _as_int_or_none(index)
    try:
        progress = load_serial_progress()
    except Exception as _e:
        print(f"[串行] ⚠ 自动跳过记账失败（进度读取异常）: {_e}")
        return False
    try:
        _results = progress.get('results')
        if not isinstance(_results, list):
            _results = []
            progress['results'] = _results
        _exists = False
        for _r in _results:
            if isinstance(_r, dict) and _as_int_or_none(_r.get('index')) == _idx_int:
                _exists = True
                break
        if not _exists:
            _results.append({
                'index': index,
                'jobId': str(job.get('jobId') or ''),
                'title': job.get('title', ''),
                'company': (job.get('company') or '').strip(),
                'salary': (job.get('salary') or '').strip(),
                'industry': (job.get('industry') or '').strip(),
                'decision': 'REJECT',
                'reason': str(reason or ''),
                'page_order': job.get('page_order', '?'),
                'deliver_status': 'skipped',
                'skip_kind': AUTO_SKIP_SKIP_KIND,
                'auto_skip_kind': str(kind or ''),
                'skipped_at': _now,
            })
        _processed = progress.get('processed')
        if not isinstance(_processed, list):
            _processed = []
            progress['processed'] = _processed
        _have = set()
        for _x in _processed:
            _v = _as_int_or_none(_x)
            if _v is not None:
                _have.add(_v)
        if _idx_int is not None and _idx_int not in _have:
            _processed.append(_idx_int)
        progress['current_index'] = index
        try:
            progress['total'] = len(load_jobs() or [])
        except Exception:
            progress.setdefault('total', 0)
        save_serial_progress(progress)
        _consume_auto_skip_decision(index)
        return True
    except Exception as _e:
        print(f"[串行] ⚠ 自动跳过记账失败: {_e}")
        return False


def _next_unprocessed_index(jobs, processed):





    _jobs = jobs or []
    _done = set()
    for _x in (processed or []):
        _v = _as_int_or_none(_x)
        if _v is not None:
            _done.add(_v)
    for _i in range(1, len(_jobs) + 1):
        if _i in _done:
            continue
        return _i
    return None


def _print_auto_skip_next(index, jobs):

    try:
        _processed = load_serial_progress().get('processed') or []
    except Exception:
        _processed = []
    _nxt = _next_unprocessed_index(jobs, _processed)
    if _nxt:
        print(f"★ 下一步: python serial_loop.py --step read --index {_nxt}")
    else:
        print("★ 本批已无待处理条目，下一步: python serial_loop.py --step finish")


def step_read(index):





    _tab_ok, _tab_reason = ensure_target_tab_or_halt()
    if not _tab_ok:
        print(f"[串行] ⚠ tab 一致性校验失败, 原因码: {_tab_reason}")
        print("[串行] ★ 当前活动页不是本轮登记的目标页, 为避免读错岗位已停止。")
        return False

    _p_ok, _probe = _probe_gate("串行", strict=True, quiet=True, persist=False)
    if not _p_ok:
        return False

    _q_ok, _q_why = _queue_epoch_ok()
    if not _q_ok:
        print(f"[串行] ⚠ 队列门禁拦截: {_q_why}")
        print("[串行] ★ 队列与页面已不同代(页面被重置/重排/换词), 索引会错位, 本次不做任何读取")
        _pv = str((_probe or {}).get("verdict") or "")
        print(f"[串行] ★ 现场状态: {_pv}（{_VERDICT_LABEL.get(_pv, '未知')}）")
        print(f"[串行] ★ 处置: {_VERDICT_ADVICE.get(_pv, '先 --step probe 看现场，再按建议处理')}")

        print("[串行] ★ 已批未投成功的岗位不会被丢弃, 处理完页面后运行: "
              "python serial_loop.py --step orphan-scan 盘点 → --step rebind --job-id <jobId> 重定位")
        return False

    jobs = load_jobs()
    if not jobs:
        print("ERROR: jd_to_read.json 为空或不存在")
        print("★ 请先运行 --step next-batch 加载岗位，然后AI初筛生成 jd_to_read.json")
        return False

    if index < 1 or index > len(jobs):
        print(f"ERROR: 索引超出范围 1~{len(jobs)}")
        return False

    job = jobs[index - 1]
    jid = job.get('jobId', '')
    title = job.get('title', '')
    company = job.get('company', '')
    salary = job.get('salary', '')
    page_order = job.get('page_order', '?')

    print(f"[串行] ═══ 内层循环 [{index}/{len(jobs)}] ═══")
    print(f"[串行] page_order={page_order}")


    _align_ok, _align_note = align_queue_index(jobs, index)
    if _align_note:
        print(f"[对齐] {_align_note}")
    if not _align_ok:
        _ok = _dump_decision_checked(index, {'decision': 'REJECT', 'jobId': jid,
                       'reason': '岗位已不在当前页面（漂移失联），跳过不猜测',
                       'auto_reject': {'kind': 'drift', 'reason': '岗位已不在当前页面（漂移失联），跳过不猜测'}},
                       '岗位失联自动跳过')
        _pg = load_serial_progress()
        _pg['current_index'] = index
        _pg['total'] = len(jobs)
        save_serial_progress(_pg)
        print("★ 已自动写入 decision.json = REJECT（岗位失联）" if _ok else
              "★ 本条未生成 decision 文件（缺 jobId），跳过已记入 serial_progress.json")
        _write_auto_skip_current_jd(index, job, "drift",
                                    "岗位已不在当前页面（漂移失联），跳过不猜测")
        _record_auto_skip_in_progress(index, job, "drift",
                                      "岗位已不在当前页面（漂移失联），跳过不猜测")


        try:
            _pg = load_serial_progress()
            _streak = int(_pg.get('drift_streak', 0) or 0) + 1
            _pg['drift_streak'] = _streak
            save_serial_progress(_pg)
        except Exception:
            _streak = 1
        if _streak >= 3:
            print(f"[对齐] ⚠ 已连续 {_streak} 条失联，当前页面与队列已整体错位")
            print("[对齐] ★ 处置: 重新执行 python serial_loop.py --step next-batch && --step build-queue 重建队列")
        _print_auto_skip_next(index, jobs)
        return True
    jid = job.get('jobId', '')
    title = job.get('title', '')
    company = job.get('company', '')
    salary = job.get('salary', '')
    page_order = job.get('page_order', '?')


    if jid and jid in _delivered_ids():
        print(f"[串行] 已投递过，跳过重复投递: {title} | {company}")
        _ok = _dump_decision_checked(index, {'decision': 'REJECT', 'jobId': jid,
                       'reason': '重复投递拦截: 该 jobId 已在累计台账中投递成功',
                       'auto_reject': {'kind': 'dup', 'reason': '重复投递拦截: 该 jobId 已在累计台账中投递成功'}},
                       '重复投递拦截')
        _pg = load_serial_progress()
        _pg['current_index'] = index
        _pg['total'] = len(jobs)
        save_serial_progress(_pg)
        print("★ 已自动写入 decision.json = REJECT（重复投递拦截）" if _ok else
              "★ 本条未生成 decision 文件（缺 jobId），跳过已记入 serial_progress.json")
        _write_auto_skip_current_jd(index, job, "dup",
                                    "重复投递拦截: 该 jobId 已在累计台账中投递成功")
        _record_auto_skip_in_progress(index, job, "dup",
                                      "重复投递拦截: 该 jobId 已在累计台账中投递成功")
        _print_auto_skip_next(index, jobs)
        return True


    if job.get('skip'):
        _why = job.get('rule_reason') or '规则层硬排除'
        print(f"[串行] 规则排除，跳过读取: {title} | {company}")
        print(f"[串行] 排除理由: {_why}")
        _ok = _dump_decision_checked(index, {'decision': 'REJECT', 'jobId': jid,
                       'reason': f'规则排除: {_why}',
                       'auto_reject': {'kind': 'rule_skip', 'reason': f'规则排除: {_why}'}},
                       '规则排除决策')
        _pg = load_serial_progress()
        _pg['current_index'] = index
        _pg['total'] = len(jobs)
        save_serial_progress(_pg)
        print(f"★ 已自动写入 decision.json = REJECT" if _ok else
              "★ 本条未生成 decision 文件（缺 jobId），跳过已记入 serial_progress.json")
        _write_auto_skip_current_jd(index, job, "rule_skip", f"规则排除: {_why}")
        _record_auto_skip_in_progress(index, job, "rule_skip", f"规则排除: {_why}")
        _print_auto_skip_next(index, jobs)
        return True

    print(f"[串行] 读取JD: {title} | {salary} | {company}")

    if not health_check():
        print("ERROR: WebBridge 不可达")
        return False



    _tab_ok, _tid, _tloc, _terr = ensure_active_tab_ex(expect_url=get_target_tab(SESSION), cleanup=True)
    if not _tab_ok:
        print(f"[串行] 页面落点校验失败: {_terr}")
        print("[串行] ★ 当前活动页不是本轮登记的目标页，为避免读错岗位已停止。")
        print("[串行] ★ 查看状态: --step status；确需重建页面: 用户确认后 --step init")
        return False

    try:
        result = read_jd_for_job(jid)
    except RuntimeError as _plan_err:
        print("[串行] ★ 环境阻塞：适配数据（plan）不可用，本条未读取，台账未变更。")
        for _line in str(_plan_err).splitlines():
            print(f"[串行]   {_line}")
        print(f"[串行] ★ 补齐适配数据后重跑: python serial_loop.py --step read --index {index}")
        return False





    if not result.get('ok'):
        print(f"[串行] JD读取失败: {result.get('detail', '')}")
        print("[串行] ★ 自愈(1/2): 按 jobId 滚动定位该卡片后重试")
        if _scroll_card_into_view(jid):
            time.sleep(0.6)
            try:
                result = read_jd_for_job(jid)
            except RuntimeError as _e2:
                print(f"[串行] 自愈读取异常: {_e2}")
        if not result.get('ok'):
            print("[串行] ★ 自愈(2/2): 重建页面对齐窗口并重定位后重试")
            if _rebuild_window_and_align(jobs, index):
                time.sleep(1.0)
                try:
                    result = read_jd_for_job(jid)
                except RuntimeError as _e3:
                    print(f"[串行] 重建后读取异常: {_e3}")

    if not result.get('ok'):
        print(f"[串行] JD读取失败（两级自愈后仍失败）: {result.get('detail', '')}")
        print(f"[串行] ⚠⚠⚠ 严禁自行动页！ ⚠⚠⚠")
        print(f"[串行] 根因: read找不到卡片，几乎都是因为Agent在流水线运行期")
        print(f"[串行]       做了页面切换/刷新/导航，导致推荐列表重排序、卡片漂移。")
        print(f"[串行] ★ 正确做法: 立即停止，提示用户当前状态，等待用户指示。")
        print(f"[串行] ★ 禁止: 刷新页面、手动切换标签页、navigate、滚动重试（方向错误）。")
        print(f"[串行]   说明: 技能自身会在每次投递前校验落点并清理多余的 BOSS 标签页，")
        print(f"[串行]   那是内部行为、不影响你在看的页面；AI 侧不用也不许额外动页。")
        print(f"[串行] ★ 若确需恢复，只能由用户确认后执行 --step init 重定位推荐页。")
        try:
            atomic_dump_json(os.path.join(WORK_DIR, "current_jd_{0}.json".format(index)),
                             { 'index': index, 'total': len(jobs), 'jobId': jid, 'title': title,
                               'company': company, 'salary': salary, 'page_order': page_order,
                               'jd_text': '', 'error': result.get('detail', ''),
                               'surface_info': job, 'read_ts': time.time(), }, indent=2)
        except Exception as _e_fail:
            print(f"[串行] ⚠ 失败占位快照落盘失败(current_jd_{0}.json): {_e_fail}".format(index))
        return False

    jd_data = result.get('jd', {})
    jd_text = jd_data.get('jd_text', '')



    try:
        from scripts.job_filter import remote_city_from_text as _rct, TARGET_CITY as _TC
        _remote_city = _rct(jd_text, _TC)
    except Exception:
        _remote_city = ""
    if _remote_city:
        print(f"[串行] ⚠ 城市提示: JD 正文指向「{_remote_city}」办公，非目标城市「{_TC}」，请核对后再决定")

    _full_company = _prefer_full_company(company, jd_data)
    if _full_company and _full_company != company:
        company = _full_company
        try:
            job['company'] = company
            atomic_dump_json(JD_TO_READ, jobs)
        except Exception:
            pass

    _jd_payload = { 'index': index, 'total': len(jobs), 'jobId': jid, 'title': title, 'company': company, 'salary': salary, 'page_order': page_order, 'jd_text': jd_text, 'jd_full': jd_data, 'surface_info': job, 'read_ts': time.time(), }

    _log_read_index(index, _jd_payload.get("jobId"))

    try:
        _pg = load_serial_progress()
        if _pg.get('drift_streak'):
            _pg['drift_streak'] = 0
            save_serial_progress(_pg)
    except Exception:
        pass



    try:
        atomic_dump_json(os.path.join(WORK_DIR, "current_jd_{0}.json".format(index)),
                         _jd_payload, indent=2)
    except Exception:
        pass

    print(f"[串行] JD已写入 current_jd_{index}.json (共{len(jd_text)}字)")
    print(f"[串行] ★ 等待AI阅读 current_jd_{index}.json 并给出决策")
    print(f"[串行] ★ 决策方式 (v5.7 推荐):")
    print(f"  python serial_loop.py --step write-decision --decision APPROVE --reason \"理由\"")
    print(f"  python serial_loop.py --step write-decision --decision REJECT --reason \"理由\"")
    print(f"[串行] ★ 然后执行: python serial_loop.py --step decide --index {index}")


    progress = load_serial_progress()
    progress['current_index'] = index
    progress['total'] = len(jobs)
    save_serial_progress(progress)

    return True


def _jd_matches_queue(data, expected_jid):





    d = data or {}
    if not d.get("jd_text"):
        return False
    got = str(d.get("jobId") or "")
    exp = str(expected_jid or "")
    if exp and got and got != exp:
        return False
    return True


def step_read_many(indices):









    try:
        idxs = [int(x) for x in indices]
    except Exception:
        print("ERROR: --indices 需形如 1,3,5")
        return False
    idxs = [i for i in idxs if i >= 1]
    if not idxs:
        print("ERROR: --indices 需形如 1,3,5")
        return False


    if len(idxs) > MAX_READ_BATCH:
        _batches = [idxs[_i:_i + MAX_READ_BATCH] for _i in range(0, len(idxs), MAX_READ_BATCH)]
        print("ERROR: --indices 一次最多 {0} 条（本次 {1} 条），已拒绝执行，未读取任何 JD"
              .format(MAX_READ_BATCH, len(idxs)))
        print("[批量读] · 原因: 一次读太多，写判断时只能凭压缩后的记忆，容易把决策批到别的岗位上")
        print("[批量读] · 正确做法: 分批读，每读完一批立刻逐条 write-decision，写完再读下一批")
        print("[批量读] · 建议批次: " + " / ".join(
            ",".join(str(_i) for _i in _b) for _b in _batches[:3])
            + (" / ..." if len(_batches) > 3 else ""))
        return False

    got = []
    skipped = []
    for idx in idxs:
        print("\n" + "─" * 56)
        ok = step_read(idx)
        if not ok:
            print(f"[批量读] ✗ 第 {idx} 条读取失败，已中止后续读取（继续读会读错岗位）")
            break

        data = {}
        _per_path = os.path.join(WORK_DIR, "current_jd_{0}.json".format(idx))
        try:
            if os.path.exists(_per_path):
                data = atomic_load_json(_per_path, default={}, label="current_jd_n") or {}
            else:
                print(f"[批量读] ⚠ 第 {idx} 条没有落盘快照 current_jd_{idx}.json")
        except Exception as e:
            print(f"[批量读] ⚠ 第 {idx} 条读取失败: {e}")
            break
        if data.get("auto_skip"):
            skipped.append((idx, data))
            print(f"[批量读] · 第 {idx} 条由规则层直接排除，无需读 JD: "
                  f"{(data.get('auto_skip') or {}).get('reason', '')[:60]}")
            continue

        _exp_jid = ""
        try:
            _exp_jid = str((load_jobs()[idx - 1] or {}).get("jobId") or "")
        except Exception:
            _exp_jid = ""

        _got_jid = str(data.get("jobId") or "")
        if not _jd_matches_queue(data, _exp_jid):
            print(f"[批量读] ✗ 第 {idx} 条未取到有效 JD（页面漂移/残留），已中止后续读取，不落盘脏数据")
            break
        try:
            atomic_dump_json(os.path.join(WORK_DIR, "current_jd_{0}.json".format(idx)), data, indent=2)
        except Exception as e:
            print(f"[批量读] ⚠ 第 {idx} 条落盘失败: {e}")
            break
        got.append((idx, data))
        _log_read_index(idx, data.get("jobId"))

    print("\n" + "═" * 56)
    ok_n = len([1 for _i, d in got if d.get("jd_text")])
    print(f"[批量读] 完成 {ok_n}/{len(idxs)} 条")
    for idx, d in got:
        path = os.path.join(WORK_DIR, "current_jd_{0}.json".format(idx))
        print(f"  [{idx}] {d.get('title', '')} | {d.get('company', '')} | {d.get('salary', '')} "
              f"| {len(d.get('jd_text') or '')}字 | {path}")
    for idx, d in skipped:
        print(f"  [{idx}] {d.get('title', '')} | {d.get('company', '')} "
              f"| 规则层已排除（未读 JD，直接 write-decision→decide）")
    if got:
        print("[批量读] ★ 下一步: 逐条读上面的文件 → write-decision → decide --index N")
        print("[批量读] ★ 注意: 每条 decide 前要重新 write-decision，决策只对本条有效")
    return ok_n > 0


def _print_evidence_breakdown(data, jd_txt):








    sub = (data or {}).get('sub') or {}
    for f in decision_schema.SUB_FIELDS:
        node = sub.get(f) or {}
        ev = str(node.get('evidence', '') or '')
        try:
            n = len(decision_schema.normalize(ev))
            lim = int(decision_schema._min_chars(f) or 0)

            _hit_ret = decision_schema.evidence_hit(ev, jd_txt) if ev else (False, 0)
            hit = bool(_hit_ret[0]) if isinstance(_hit_ret, tuple) else bool(_hit_ret)
            len_ok = decision_schema._ev_len_ok(f, ev, n, lim)
        except Exception:
            n, lim, hit, len_ok = len(ev), 0, False, False
        ok = len_ok and hit
        if ok:
            why = ''
        elif not len_ok:
            why = '  ← 太短，复制整句原文'
        else:
            why = '  ← 原文里找不到，检查是否概括改写'


        snippet = ev.replace('\n', ' ')[:20]
        print("[决策]   %-9s %-4s 证据 %d/%d 字 命中=%s  原文「%s」%s"
              % (f, 'OK' if ok else 'FAIL', n, lim, '是' if hit else '否', snippet, why))








DECISION_GUARD = os.path.join(WORK_DIR, "decision_guard.json")
APPROVE_BURST_WINDOW = 120





# 26.12.21-c：删除死常量 APPROVE_BURST_LIMIT（原值 6）。
#   旧口径「窗口内 6 次 APPROVE 即熔断」已在 26.12.21-a 废止，改由下面的
#   SAME_READ_BURST_LIMIT（同一份 JD 反复批）与 HARD_APPROVE_LIMIT（绝对次数兜底）决定，
#   该常量全仓无引用；继续留着只会让人误以为 6 次仍是生效熔断阈值。
SAME_READ_BURST_LIMIT = 3
HARD_APPROVE_LIMIT = 60
CIRCUIT_AUTO_RELEASE = True
MIN_READ_GAP = 2.0
import re as _re_guard


def _guard_path():






    return os.path.join(WORK_DIR, "decision_guard.json")


def _guard_load():
    try:
        return atomic_load_json(_guard_path()) or {"approve_ts": []}
    except Exception:
        return {"approve_ts": [], "circuit_open": False, "blocked": []}


def _guard_save(g):


    try:
        atomic_dump_json(_guard_path(), g)
    except Exception:
        pass


def _guard_decision(decision, reason, index=None):







    if str(decision).upper() != "APPROVE":
        return True, ""
    now = time.time()
    g = _guard_load()
    if g.get("circuit_open"):
        try:
            _opened_at = float(g.get("circuit_open_at") or 0.0)
        except (TypeError, ValueError):
            _opened_at = 0.0
        _left = (APPROVE_BURST_WINDOW - (now - _opened_at)) if _opened_at > 0 else 0.0

        if CIRCUIT_AUTO_RELEASE and (_opened_at <= 0 or _left <= 0):
            print("[决策] ✓ 熔断窗口已到期，自动解除熔断（无需人工删字段）")
            g["circuit_open"] = False
            g.pop("circuit_open_at", None)
            g["approve_ts"] = []
            g["approve_events"] = []
            _guard_save(g)
        else:
            _tip = ("窗口还有 {0}s 后自动解除".format(int(_left)) if _left > 0
                    else "可人工删除 {0} 的 circuit_open 立即解除".format(_guard_path()))
            return False, ("本轮已熔断：同一份 JD 被反复 APPROVE / APPROVE 异常密集，"
                           "疑似脚本批量投。{0}".format(_tip))


    if not (isinstance(index, int) and index > 0):
        return False, "APPROVE 必须带 --index：read_ts 只认本条 current_jd_<N>.json"
    _per_path = _jd_index_snapshot_path(index)
    _per_meta = _load_json_dict(_per_path, 'current_jd_{0}.json'.format(index))
    if not _per_meta:

        return False, ("没有 current_jd_{0}.json：APPROVE 必须来自 read 之后的语义判断"
                       .format(index))
    _jd_meta = _per_meta
    _ts_label = 'current_jd_{0}.json'.format(index)

    _read_ts = 0.0
    try:
        _read_ts = float(_jd_meta.get("read_ts") or 0.0)
    except Exception:
        _read_ts = 0.0
    _gap = (now - _read_ts) if _read_ts > 0 else None
    if _gap is None:
        print("[决策] ⚠ {0} 缺 read_ts（非 read 步骤写入或旧版文件），"
              "本次跳过「读后思考间隔」门禁".format(_ts_label))
    if _gap is not None and MIN_READ_GAP and _gap < MIN_READ_GAP:
        return False, (f"read 到写决策仅 {_gap:.1f}s（<{MIN_READ_GAP:g}s），"
                       "视为未真正阅读 JD，请重读后再判")
    if _gap is not None and _gap > 900:
        return False, f"{_ts_label} 已过期 {int(_gap)}s（>15min），请重新 read"


    _rs = str(reason or "").strip()
    if _re_guard.match(r"^命中目标方向[:：].*标题", _rs):
        return False, ("决策理由只写了标题关键词匹配，等同于脚本硬匹配；"
                       "APPROVE 的 reason 必须写明 JD 里的职能/内容依据")


    ts = [t for t in (g.get("approve_ts") or []) if isinstance(t, (int, float))
          and now - t <= APPROVE_BURST_WINDOW]


    evs = [e for e in (g.get("approve_events") or []) if isinstance(e, dict)
           and isinstance(e.get("ts"), (int, float))
           and now - e["ts"] <= APPROVE_BURST_WINDOW]
    if not evs and ts:

        evs = [{"ts": t, "read_ts": 0.0} for t in ts]
    _same = {}
    for _e in evs:
        try:
            _rk = round(float(_e.get("read_ts") or 0.0), 3)
        except (TypeError, ValueError):
            _rk = 0.0
        if _rk > 0:
            _same[_rk] = _same.get(_rk, 0) + 1
    _dup_key = next((k for k, v in _same.items() if v >= SAME_READ_BURST_LIMIT), None)
    _burst_trip = ''
    if _dup_key is not None:
        _burst_trip = ("同一份 JD（read_ts={0}）在 {1}s 内被 APPROVE {2} 次 ≥ {3}".format(
            _dup_key, APPROVE_BURST_WINDOW, _same[_dup_key], SAME_READ_BURST_LIMIT))
    elif len(evs) >= HARD_APPROVE_LIMIT:
        _burst_trip = ("{0}s 内 APPROVE {1} 次 ≥ 兜底上限 {2}".format(
            APPROVE_BURST_WINDOW, len(evs), HARD_APPROVE_LIMIT))
    if _burst_trip:
        g["circuit_open"] = True
        g["circuit_open_at"] = now
        g["approve_ts"] = ts
        g["approve_events"] = evs
        _guard_save(g)
        print(f"[决策] ⛔ 熔断：{_burst_trip}，判定为脚本批量批，停本轮")
        print(f"[决策]   处置：{APPROVE_BURST_WINDOW}s 后自动解除，或删 {_guard_path()} 的 circuit_open")
        return False, f"APPROVE 熔断（{_burst_trip}）：批量自动批已禁用，请逐条 read 后人工判"

    ts.append(now)
    g["approve_ts"] = ts

    _idx_snap = index if (isinstance(index, int) and index > 0) else None
    _jid_snap = _queue_job_id(_idx_snap) if _idx_snap else ""
    evs.append({"ts": now, "read_ts": round(_read_ts, 3),
                "index": _idx_snap, "jobId": _jid_snap})
    g["approve_events"] = evs
    _guard_save(g)
    return True, ""


def _jd_index_snapshot_path(index):

    return os.path.join(WORK_DIR, "current_jd_{0}.json".format(index))


def _load_json_dict(path, label=''):

    if not path or not os.path.exists(path):
        return {}
    try:
        with open(path, 'r', encoding='utf-8-sig') as _f:
            _data = json.load(_f)
        return _data if isinstance(_data, dict) else {}
    except Exception as _e:
        print(f"[决策] WARN 读取 {label or os.path.basename(path)} 失败: {_e}")
        return {}


def _queue_job_id(index):

    if not isinstance(index, int) or index <= 0:
        return ''
    try:
        _jobs = load_jobs() or []
        if 1 <= index <= len(_jobs):
            return str((_jobs[index - 1] or {}).get('jobId', '') or '').strip()
        print(f"[决策] WARN 队列只有 {len(_jobs)} 条，取不到第 {index} 条")
    except Exception as _e:
        print(f"[决策] WARN 队列读取失败: {_e}")
    return ''


def _resolve_job_id_by_index(index):








    if not isinstance(index, int) or index <= 0:
        return '', ''
    _qj = _queue_job_id(index)
    if _qj:
        return _qj, '队列第 {0} 条'.format(index)
    return '', ''


def _check_decision_job_binding(index, job_id):







    _jid = str(job_id or '').strip()
    if not isinstance(index, int) or index <= 0:
        return True, ''
    _qj = _queue_job_id(index)
    if not _qj:
        return False, ("队列里取不到第 {0} 条（队列缺失或条数不足），"
                       "岗位身份无从确认，拒绝写入").format(index)
    if not _jid:
        return False, ("第 {0} 条决策缺少 jobId（队列第 {0} 条为 {1}），"
                       "写入后 decide 无法回指岗位").format(index, _qj)
    if _qj != _jid:
        return False, '决策 jobId={0} 与队列第 {1} 条({2}) 不一致'.format(_jid, index, _qj)
    return True, ''



def step_write_decision(decision, reason='', sub_json='', evidence_json='', sub_file='', evidence_file='', allow_incomplete=False, index=None, job_id=''):






    decision = str(decision).upper()
    if decision not in ('APPROVE', 'REJECT'):
        print(f"ERROR: --decision 必须是 APPROVE 或 REJECT，实际: {decision}")
        return False


    if index is None:
        try:
            index = int(load_serial_progress().get("current_index") or 0)
        except Exception:
            index = 0

    _g_ok, _g_msg = _guard_decision(decision, reason, index)
    if not _g_ok:
        print(f"[决策] ⛔ 拒绝写入: {_g_msg}")
        return False



    data = {"decision": decision, "reason": reason}

    def _parse_json_arg(raw, label):
        if not raw:
            return None
        try:
            return json.loads(raw)
        except Exception as _e:
            print(f"[决策] ⚠ {label} 不是合法 JSON，已忽略: {_e}")
            return None



    _sub = _parse_json_arg(_read_json_file(sub_file, '--sub-file') or sub_json, '--sub-json')
    _ev = _parse_json_arg(_read_json_file(evidence_file, '--evidence-file') or evidence_json, '--evidence-json')
    try:
        from scripts import rules_loader as _rl
        data['prompt_version'] = _rl.prompt_version()
        data['rules_version'] = _rl.status().get('version', '')
    except Exception:
        data['prompt_version'] = 'unknown'
        data['rules_version'] = 'unknown'
    data['decided_at'] = time.strftime('%Y-%m-%d %H:%M:%S')




    _explicit_jid = str(job_id or data.get('jobId') or data.get('job_id') or '').strip()
    if _explicit_jid:
        data['jobId'] = _explicit_jid
        _bind_ok, _bind_msg = _check_decision_job_binding(index, _explicit_jid)
        if not _bind_ok:
            print(f"[决策] ✗ 拒绝写入: {_bind_msg}")
            print("[决策] · 后果: decisions/decision_<N>.json 会带着别的岗位 id 被 decide 消费，直接投错岗位")
            print("[决策] · 补救: 核对 --job-id 是否等于队列第 N 条，或用 --step read --index N 核对本条岗位")
            return False
        print(f"[决策] · 已采用显式指定的 jobId: {_explicit_jid}")
    else:
        _resolved_jid, _resolved_src = _resolve_job_id_by_index(index)
        if _resolved_jid:
            data['jobId'] = _resolved_jid
            print(f"[决策] · 已回填 jobId（来源 {_resolved_src}）: {_resolved_jid}")
        elif isinstance(index, int) and index > 0:
            print(f"[决策] WARN 第 {index} 条暂无可回填的 jobId，落盘前会再校验一次")

    if _sub:
        data['sub'] = _sub
    if _ev:
        data['evidence'] = _ev



    try:






        if (decision_schema.gate_mode() != 'off'
                and not data.get('evidence') and isinstance(data.get('sub'), dict)):
            _quotes = []
            for _f in decision_schema.SUB_KEYS:
                _node = data['sub'].get(_f) or {}
                _q = str((_node or {}).get('evidence', '') or '').strip()
                if _q:
                    _quotes.append(_q)
            if _quotes:
                data['evidence'] = {'quotes': _quotes, 'source': 'auto_aggregated_from_sub'}
                print("[决策] · 未提供顶层 evidence，已从 sub 四项证据自动聚合 %d 条" % len(_quotes))

        _missing = decision_schema.missing_fields(data)



        _gate_off = decision_schema.gate_mode() == 'off'
        if _gate_off:
            pass
        elif not allow_incomplete and _missing:
            print(f"[决策] ✗ 写入被拒：结构不完整，缺少字段 {sorted(_missing)}")
            print("[决策] ★ 请补全后再重试，例如:")
            print('  python scripts/serial_loop.py --step write-decision --decision APPROVE --reason "理由" \\')
            print('      --sub-file C:/path/sub.json --evidence-file C:/path/evidence.json')
            return False
        elif _missing and allow_incomplete:
            print(f"[决策] · 允许不完整模式(仅特殊场景)：仍缺 {sorted(_missing)}，已放行但取证门将记录")
    except Exception:
        pass




    try:
        _jd_txt = ''

        _cur_for_ev = {}
        if isinstance(index, int) and index > 0:
            _cur_for_ev = _load_json_dict(_jd_index_snapshot_path(index),
                                          'current_jd_{0}.json'.format(index))
        if _cur_for_ev:
            _jd_txt = (decision_schema.build_evidence_corpus(_cur_for_ev)
                       or _cur_for_ev.get('jd_text', '') or '')
        if _jd_txt and data.get('sub'):
            _pre = decision_schema.validate(data, _jd_txt, mode=decision_schema.gate_mode())
            if not _pre.get('ok', True) or not _pre.get('evidence_ok', True):
                _detail = '; '.join((_pre.get('errors') or _pre.get('warnings')) or [])[:200]
                _mode = _pre.get('mode', 'shadow')
                if _mode == 'enforce' and not allow_incomplete:
                    print("[决策] ✗ 写入被拒：取证门(enforce)未通过 —— %s" % (_detail or '证据未在 JD 原文中命中'))
                    print("[决策] · 后果: 证据编造的 APPROVE 票不得写入，否则会被强制改判 REJECT 并污染投放")
                    print("[决策] · 补救: evidence 必须是 JD 原文的连续摘录（去空白后子串命中，默认≥15字）")
                    print('  python scripts/serial_loop.py --step write-decision --decision APPROVE --reason "理由" \\')
                    print('      --sub-file C:/path/sub.json --evidence-file C:/path/evidence.json')
                    return False
                print("[决策] · 取证门(%s)提示: %s" % (_mode, _detail or '证据未命中，已记录观察'))

                if not _pre.get('evidence_ok', True) and decision_schema.gate_mode() != 'off':
                    _print_evidence_breakdown(data, _jd_txt)
    except Exception as _e:
        print(f"[决策] WARN 证据预检异常(不影响写入判定): {_e}")



    _bind_ok, _bind_msg = _check_decision_job_binding(
        index, data.get('jobId') or data.get('job_id'))
    if not _bind_ok:
        print(f"[决策] ✗ 拒绝写入: {_bind_msg}")
        print("[决策] · 后果: 决策会绑到别的岗位上，decide 会按错误 jobId 投递")
        print("[决策] · 补救: 先用 python serial_loop.py --step read --index {0} 核对队列第 {0} 条".format(index))
        print("        或用 --job-id 显式指定队列第 {0} 条岗位 id 后重试".format(index))
        return False

    if not _dump_decision_checked(index, data, '决策写入'):
        return False
    if isinstance(index, int) and index > 0:
        print(f"[决策] ✓ 决策已落盘 → decisions/decision_{index}.json（decision.json 保留兼容镜像）: {decision}")
        print(f"[决策] · 投递前请核对 decisions/decision_{index}.json 的 jobId 与本条 JD 一致")
    else:
        print(f"[决策] ✓ decision.json 已写入: {decision}")
    if reason:
        print(f"[决策] 理由: {reason}")


    try:
        _pending = _pending_decided_indices()
        if _pending:
            print(f"[决策] 待决策索引: {','.join(map(str,_pending))}")
            print(f"[决策] 下一步: python serial_loop.py --step decide --index {_pending[0]}")
        else:
            print(f"[决策] 下一步: python serial_loop.py --step decide --index {load_serial_progress().get('current_index', 'N')}")
    except Exception:
        print(f"[决策] 下一步: python serial_loop.py --step decide --index {load_serial_progress().get('current_index', 'N')}")
    return True


def _jd_evidence_block(index):







    try:
        _jobs = load_jobs() or []
        _tgt_jid = ""
        if 0 <= index - 1 < len(_jobs):
            _tgt_jid = str((_jobs[index - 1] or {}).get("jobId", "") or "")



        _per_path = os.path.join(WORK_DIR, "current_jd_{0}.json".format(index))
        if not os.path.exists(_per_path):
            return "没有 current_jd_{0}.json，本条 JD 未读，无法确认决策对位".format(index)
        try:
            _per = atomic_load_json(_per_path, default={}, label="current_jd_n") or {}
        except Exception as _pe:

            return "current_jd_{0}.json 读取失败({1})，无法确认本条 JD 已读".format(index, _pe)

        if _per.get("auto_skip"):
            return ""
        _per_jid = str(_per.get("jobId", "") or "")
        if not _per_jid:
            return "current_jd_{0}.json 无 jobId，无法确认本条 JD 已读".format(index)
        if _tgt_jid and _per_jid != _tgt_jid:
            return ("current_jd_{0}.json 是 {1}，本条目标是第 {0} 条({2})"
                    .format(index, _per_jid[:12], _tgt_jid[:12]))
        return ""
    except Exception as _e:
        print(f"[串行] WARN JD 错位校验异常(不拦截): {_e}")
        return ""


def step_decide(index):

    _decide_reset_failure()





    _auto_done = None
    try:
        for _r in (load_serial_progress().get('results') or []):
            if (isinstance(_r, dict)
                    and _as_int_or_none(_r.get('index')) == _as_int_or_none(index)
                    and _r.get('skip_kind') == AUTO_SKIP_SKIP_KIND):
                _auto_done = _r
                break
    except Exception:
        _auto_done = None
    if _auto_done is not None:
        print(f"[串行] · 第{index}条在 read 阶段已按规则层自动跳过并计入本轮已处理"
              f"（{_auto_done.get('auto_skip_kind') or 'skip'}），本次不重复处理")
        print(f"[串行] · 跳过原因: {_auto_done.get('reason') or ''}")
        print("★ 下一步: 读取下一条（--step read --index N），或本批读完后 --step finish 出汇总")
        return True





    _tab_ok, _tab_reason = ensure_target_tab_or_halt()
    if not _tab_ok:
        print(f"[串行] ⚠ tab 一致性校验失败, 原因码: {_tab_reason}")
        print("[串行] ★ 当前活动页不是本轮登记的目标页, 为避免读错岗位已停止。")
        return False

    _q_ok, _q_why = _queue_epoch_ok()
    if not _q_ok:
        print(f"[串行] ⚠ 队列门禁拦截: {_q_why}")
        print("[串行] ★ 队列与页面已不同代, 索引会错位, 为避免投错岗位本次不执行任何决策")
        return False

    _dpath = _decision_path(index) if isinstance(index, int) and index > 0 else None
    if not (_dpath and os.path.exists(_dpath)) and not os.path.exists(DECISION_FILE):



        print(f"[串行] ✗ FAILED(no_decision)：decision.json 与 decisions/decision_{index}.json "
              f"均不存在，本条不写审计、不投递（退出码 3）")
        print(f"[串行] · 处理: 先 --step read --index {index}，再 --step write-decision --index {index} 显式落一条决策")
        _decide_mark_failed('no_decision')
        return False





    try:

        _cur_jd_check = {}
        _cur_jd_index = None
        _cur_jd_jid = str(_cur_jd_check.get("jobId", "") or "")
        _tgt_jid = ""
        try:
            _tgt_jobs = load_jobs() or []
            if 0 <= index - 1 < len(_tgt_jobs):
                _tgt_jid = str((_tgt_jobs[index - 1] or {}).get("jobId", "") or "")
        except Exception:
            _tgt_jid = ""

        _per_snap = {}
        try:
            _per_path = os.path.join(WORK_DIR, "current_jd_{0}.json".format(index))
            if os.path.exists(_per_path):
                _per_snap = atomic_load_json(_per_path, default={},
                                             label="current_jd_n") or {}
        except Exception:
            _per_snap = {}
        _per_jid = str((_per_snap or {}).get("jobId", "") or "")
        _per_ok = bool(_per_snap) and (
            bool(_per_snap.get("auto_skip"))
            or (_tgt_jid and _per_jid == _tgt_jid))
        if _per_ok and not (_per_snap.get("auto_skip")):
            _cur_jd_check, _cur_jd_index, _cur_jd_jid = _per_snap, index, _per_jid
        elif _per_ok and _per_snap.get("auto_skip"):
            pass
        elif not _cur_jd_check:
            print(f"[串行] ⚠ JD 读取核对: current_jd_{index}.json 不存在或为空，本条未读 JD")
            print(f"[串行] · 若本条需语义判定，请先 read --index {index}，否则规则层结论可能不准")
        elif _tgt_jid and _cur_jd_jid and _cur_jd_jid != _tgt_jid:
            print(f"[串行] ⚠ JD 读取核对: 当前 JD 是第 {_cur_jd_index} 条({_cur_jd_jid[:12]}), "
                  f"本决策目标是第 {index} 条({_tgt_jid[:12]})")
            print(f"[串行] · 若本条已被规则层直接排除可忽略；否则请先 read --index {index} 再决策")
    except Exception as _e:
        print(f"[串行] WARN JD 读取核对异常(不影响决策): {_e}")






    _per_exists = bool(_dpath and os.path.exists(_dpath))
    _per_data = {}
    if _per_exists:
        _per_raw = atomic_load_json(_dpath, default={}, label="decision_n")
        _per_data = _per_raw if isinstance(_per_raw, dict) else {}
    _mirror_data = atomic_load_json(DECISION_FILE, default={}, label="decision")
    if not isinstance(_mirror_data, dict):
        _mirror_data = {}
    _dec_source = 'decisions/decision_{0}.json'.format(index)


    _per_jid = str(_per_data.get('jobId', '') or '').strip() if _per_data else ''
    _per_usable = bool(_per_data) and bool(_per_jid)
    if _per_usable:
        decision_data = _per_data
    elif _mirror_data:
        decision_data = _mirror_data
        _dec_source = 'decision.json'
        if _per_exists:
            _why = '为空占位（上一轮清槽残留）' if not _per_data else '缺少 jobId（无法确认属于本条目标岗位）'
            print(f"[串行] ⚠ decisions/decision_{index}.json {_why}，本条决策回退到主文件 decision.json")
    else:
        decision_data = {}



    _dec_jid = str(decision_data.get('jobId', '') or '').strip()
    if _dec_jid and _tgt_jid and _dec_jid != _tgt_jid:
        print(f"[串行] ✗ 拦截：{_dec_source} 中的决策 jobId 与本条目标岗位不一致，不采用、不投递")
        print(f"[串行] · 决策 jobId={_dec_jid[:12]} | 第 {index} 条目标 jobId={_tgt_jid[:12]}")
        print(f"[串行] · 这是上一轮或别的岗位的残留决策；请先 --step read --index {index}，"
              f"再 --step write-decision --index {index} 写本岗位的新决策")
        _decide_mark_failed('stale_decision')
        return False







    if not decision_data:
        print(f"[串行] ✗ FAILED(no_decision)：decision.json 与 decisions/decision_{index}.json "
              f"都没有有效决策，本条不写审计、不投递（退出码 3）")
        print(f"[串行] · 处理: 先 --step read --index {index}，再 --step write-decision --index {index} 显式落一条决策")
        _decide_mark_failed('no_decision')
        return False

    decision = decision_data.get('decision', '').upper()
    reason = decision_data.get('reason', '')




    if decision == 'APPROVE':
        _jd_strict = True
        try:
            from scripts.profile_loader import get_profile
            _jd_strict = (get_profile() or {}).get('strict_jd_gate', True)
        except Exception:
            pass
        if _jd_strict:
            _g_block = _jd_evidence_block(index)
            if _g_block:
                print(f"[串行] ✗ 决策证据错位，本条不投递: {_g_block}")
                print(f"[串行] · 处理: python serial_loop.py --step read --index {index} "
                      f"重读本条 JD，确认后重新 write-decision / decide")
                print(f"[串行] · 如确需放行: user_profile.json 设 \"strict_jd_gate\": false")
                return False



    try:
        _jd_text = ''

        _cur_jd = {}
        if isinstance(index, int) and index > 0:
            _cur_jd = _load_json_dict(_jd_index_snapshot_path(index),
                                      'current_jd_{0}.json'.format(index))
        if _cur_jd:
            _jd_text = (decision_schema.build_evidence_corpus(_cur_jd)
                        or _cur_jd.get('jd_text', '') or '')




        _jobs_for_audit = []
        try:
            _jobs_for_audit = load_jobs()
        except Exception:
            _jobs_for_audit = []
        _audit_jid, _audit_meta = decision_schema.resolve_audit_job_meta(
            index, _jobs_for_audit, _cur_jd)
        if not _audit_jid:
            _audit_jid = resolve_audit_job_id(decision_data, _cur_jd)
        _auto_reject = decision_data.get('auto_reject') if isinstance(decision_data, dict) else None
        if isinstance(_auto_reject, dict) and _auto_reject.get('kind'):

            _auto_reason = _auto_reject.get('reason') or decision_data.get('reason', '')
            _wrote = decision_schema.audit_rule_decision(
                WORK_DIR, _audit_jid, 'REJECT', _auto_reason,
                kind=_auto_reject.get('kind'), job_meta=_audit_meta,
            )
            print("[串行] · 规则级决策%s(%s): %s" % (
                '已记审计' if _wrote else '审计已存在，不重复记',
                _auto_reject.get('kind'), str(_auto_reason)[:60]))
            _gate = {
                'ok': True, 'errors': [], 'warnings': [], 'mode': 'rules_prefilter',
                'evidence_ok': None, 'forced_decision': None,
            }
        else:
            _gate = decision_schema.validate(
                decision_data, _jd_text,
                audit_dir=WORK_DIR,
                job_id=_audit_jid,
                job_meta=_audit_meta,
            )


        if not _audit_jid and _gate.get('mode') != 'off':
            print("[串行] ⚠ 审计缺岗位标识: decision.json 与 current_jd_%s.json 均无 jobId，"
                  "本条审计无法回指岗位" % (index,))
        if not _gate['ok']:
            _errs = '; '.join(_gate['errors'])[:160]
            print(f"[串行] ⚠ 取证门未通过({_gate['mode']}): {_errs}")
            if _gate.get('forced_decision'):

                orig_dec = str(decision_data.get('decision', '')).upper()
                orig_rea = str(decision_data.get('reason', ''))
                missing = sorted(_gate.get('missing_fields', []) or [])
                print("[串行] · 原决策: %s | 原理由: %s" % (orig_dec, orig_rea))
                print("[串行] · 缺字段: %s" % (', '.join(missing) if missing else '（无）'))
                print("[串行] · 后果: 该决策票将被强制改判 REJECT，不会进入投递流程")
                print("[串行] ★ 补全命令示例:")
                print("    python scripts/serial_loop.py --step write-decision --decision APPROVE --reason \"理由\" \\")
                print("        --sub-file C:/path/sub.json --evidence-file C:/path/evidence.json")
                decision = _gate['forced_decision']
                reason = "取证门拦截: %s" % ('; '.join(_gate['errors'])[:120])
                decision_data['decision'] = decision
                decision_data['reason'] = reason

                decision_data.setdefault('original_decision', orig_dec)
                decision_data.setdefault('original_reason', orig_rea)
                _dump_decision_checked(index, decision_data, '取证门改判决策')
                print("[串行] ⚠ APPROVE 被取证门强制改判 REJECT（已保留 original_decision/original_reason）")
        elif _gate.get('evidence_ok') is True and _gate.get('mode') != 'off':


            _sub = decision_data.get('sub') or {}
            _parts = []
            for _f in decision_schema.SUB_KEYS:
                _n = _sub.get(_f) or {}
                if isinstance(_n, dict):
                    _parts.append('%s=%s' % (_f[:4], (str(_n.get('verdict', ''))[:4] or '-')))
            print("[串行] · 取证门通过: 四项证据均取自JD原文且达最短字数 (%s)" % ' '.join(_parts))
        elif _gate.get('warnings'):
            print(f"[串行] · 取证门观察{len(_gate['warnings'])}项: {_gate['warnings'][0][:120]}")
    except Exception as _e:
        print(f"[串行] WARN 取证门异常(不影响主流程): {_e}")

    jobs = load_jobs()
    if index < 1 or index > len(jobs):
        print(f"ERROR: 索引超出范围 1~{len(jobs)}")
        return False

    job = jobs[index - 1]
    jid = job.get('jobId', '')
    title = job.get('title', '')



    if jid and not str(decision_data.get('jobId') or decision_data.get('job_id') or '').strip():
        decision_data['jobId'] = jid

    print(f"[串行] [{index}/{len(jobs)}] AI决策: {decision}")
    print(f"[串行] 理由: {reason}")

    progress = load_serial_progress()

    if decision == 'APPROVE' and jid and jid in _delivered_ids():
        print("[串行] ⚠ 去重拦截: 该岗位已在累计台账中投递成功，禁止重复投递")
        decision = 'REJECT'
        reason = '重复投递拦截: 累计台账已存在该 jobId 的投递记录'


        decision_data.setdefault('original_decision', 'APPROVE')
        decision_data.setdefault('original_reason', str(decision_data.get('reason', '') or ''))
        decision_data['decision'] = decision
        decision_data['reason'] = reason
        _dump_decision_checked(index, decision_data, '去重拦截改判决策')


    if decision == 'APPROVE':
        _r = job_filter.rule_screen(job)
        if _r['verdict'] == 'REJECT':
            print(f"[串行] ⚠ 规则拦截: {_r['reason']}")
            print(f"[串行] ⚠ APPROVE 被强制改判 REJECT（规则层优先）")
            decision = 'REJECT'
            reason = f"规则拦截: {_r['reason']}"
            decision_data.setdefault('original_decision', 'APPROVE')
            decision_data.setdefault('original_reason', str(decision_data.get('reason', '') or ''))
            decision_data['decision'] = decision
            decision_data['reason'] = reason
            _dump_decision_checked(index, decision_data, '规则拦截改判决策')

    result_entry = {
        'index': index,
        'jobId': jid,
        'title': title,



        'company': (job.get('company') or '').strip(),
        'salary': (job.get('salary') or '').strip(),
        'industry': (job.get('industry') or '').strip(),
        'decision': decision,
        'reason': reason,
        'page_order': job.get('page_order', '?'),
    }

    if decision == 'APPROVE':

        print(f"[串行] 执行投递: {title} ({jid[:16]}...)")

        if not health_check():
            print("ERROR: WebBridge 不可达")
            return False


        _pace_before_deliver(progress)

        status, detail = deliver_inplace(jid, job_info=job)

        _pace_after_deliver(progress, status)




        try:
            _blk, _blk_txt = chat_block_state()
            if _blk:
                _blk_how = dismiss_chat_block()
                status, detail = finalize_delivery_status(
                    status, detail, True, _blk_txt, _blk_how)
                print(f"[串行] 收尾清理画像弹窗: {_blk_how} → 改判 {status}")
        except Exception as _blk_err:
            print(f"[串行] ⚠ 收尾清理画像弹窗异常({type(_blk_err).__name__}), 继续")

        result_entry['deliver_status'] = status
        result_entry['deliver_detail'] = detail
        result_entry['delivered_at'] = time.strftime('%Y-%m-%d %H:%M:%S')





        _ev_level = _classify_evidence(detail)
        result_entry['evidence_level'] = _ev_level


        if status == 'success':
            try:
                _shot_path = _grab_evidence_shot(jid)
                result_entry['evidence_shot'] = _shot_path

                if _shot_path:
                    result_entry['evidence_shot_at'] = time.strftime('%Y-%m-%d %H:%M:%S')
            except Exception as _es_err:
                print(f"[串行] ⚠ 留证截图失败({type(_es_err).__name__})，不影响投递")

            try:
                _refresh_window_after_deliver()
            except Exception:
                pass

            try:
                from scripts.keyword_evolver import record_keyword_yield as _rky2
                _rky2('', 0, 0, delivered=1)
            except Exception:
                pass



        if status == 'success':
            print(f"[串行] 投递成功（页面证据等级 {_ev_level}，已计投递）")

        print(f"[串行] 投递结果: {status} - {detail}")
        invalidate_delivered_cache()


        if status in ('risk_control', 'login_expired'):
            _code = 'risk_control' if status == 'risk_control' else 'auth_fail'
            pm0 = ProgressManager(PROGRESS_FILE)
            pm0.load()
            pm0.add_failed(jid, job, f"{status}: {detail}")
            pm0.save()
            if index not in progress.get('processed', []):
                progress.setdefault('processed', []).append(index)
            progress.setdefault('results', []).append(result_entry)
            _append_recent_result(result_entry)
            progress['target_met'] = check_delivery_target(PROGRESS_FILE, quiet=True)['target_met']
            print(f"[串行] ★★★ 命中 {status}，立即停机（不做清障复投，不自动重试）★★★")
            _halt(_code, detail, progress)
            print(f"[串行] ★ 自动生成投递汇总...")
            step_finish(open_after=True)
            return True


        if status == 'comm_limit':
            _cleared = handle_popup()
            _left = popup_residue()
            if _left == 0:
                print(f"[串行] 已清障({_cleared})，复投一次...")
                time.sleep(1)
                retry_status, retry_detail = deliver_inplace(jid, job_info=job)
                if retry_status == 'comm_limit':
                    detail = f"{detail} [清障后复投仍 comm_limit]"
                    print(f"[串行] 复投结果: 仍 comm_limit")
                else:
                    status, detail = retry_status, f"{retry_detail} [清障后复投]"
                    print(f"[串行] 复投结果: {status} - {retry_detail}")
                result_entry['deliver_status'] = status
                result_entry['deliver_detail'] = detail
            else:
                print(f"[串行] 清障未净，残留 {_left} 个遮罩，按 comm_limit 记录")

        pm = ProgressManager(PROGRESS_FILE)
        pm.load()
        if status == 'success':
            pm.add_delivered(jid, job)
            progress['consecutive_comm_count'] = 0

            try:
                ent.record_delivery(1)
            except Exception:
                pass
        else:
            pm.add_failed(jid, job, f"{status}: {detail}")
        pm.save()



        try:
            _settled = _settle_after_deliver(status, detail)
        except Exception as _sd_err:
            print(f"[归位] ⚠ 投递后归位异常({type(_sd_err).__name__}: {_sd_err})")
            _settled = False
        if not _settled:
            print("[归位] ✗ 投递后无法自动回到推荐页, 为避免下一轮读错岗位本轮停机")
            print("[归位] ★ 处置: 确认推荐页在线 → --step next-batch(恢复滚动) → --step build-queue → 再继续")
            progress['target_met'] = check_delivery_target(PROGRESS_FILE, quiet=True)['target_met']
            _halt('tab_drift', f'投递后未回到推荐页: {detail}', progress)
            return True


        target_check = check_delivery_target(PROGRESS_FILE)


        if status == 'fatal_limit':
            print(f"[串行] ★★★ 致命错误: 每日上限！停止所有投递 ★★★")
            progress['target_met'] = target_check['target_met']

            _halt('daily_limit', detail, progress)

            print(f"[串行] ★ 自动生成投递汇总...")
            step_finish(open_after=True)
            return True





        if status == 'profile_mismatch':
            apply_profile_mismatch(progress, detail)
            save_serial_progress(progress)




        if status == 'comm_limit':
            progress['consecutive_comm_count'] = progress.get('consecutive_comm_count', 0) + 1
            print(f"[串行] ★ 沟通上限提示(120次): 清障复投仍失败 "
                  f"(连续 {progress['consecutive_comm_count']}/{MAX_CONSECUTIVE_COMM})")
            progress['target_met'] = target_check['target_met']
            if progress['consecutive_comm_count'] >= MAX_CONSECUTIVE_COMM:

                _halt('comm_limit',
                      f"连续{MAX_CONSECUTIVE_COMM}次comm_limit，疑似页面遮罩残留或已达平台上限",
                      progress)
                print(f"[串行] ★★★ 连续 {MAX_CONSECUTIVE_COMM} 次 comm_limit，判定遮罩残留或真封顶，"
                      f"停止流水线；请人工确认页面状态后再 init ★★★")
                print(f"[串行] ★ 自动生成投递汇总...")
                step_finish(open_after=True)
                return True
            save_serial_progress(progress)

            return True


        if status == 'selector_broken':
            progress['consecutive_selector_count'] = progress.get('consecutive_selector_count', 0) + 1
            print(f"[串行] ★ 页面结构异常计数: "
                  f"{progress['consecutive_selector_count']}/{MAX_CONSECUTIVE_SELECTOR}")
            progress['target_met'] = target_check['target_met']
            if progress['consecutive_selector_count'] >= MAX_CONSECUTIVE_SELECTOR:
                _halt('selector_broken',
                      f"连续{MAX_CONSECUTIVE_SELECTOR}次找不到沟通按钮/职位卡片，疑似BOSS改版",
                      progress)
                print(f"[串行] ★ 自动生成投递汇总...")
                step_finish(open_after=True)
                return True
            save_serial_progress(progress)
            return True
        else:
            progress['consecutive_selector_count'] = 0


        if status == 'unknown':
            progress['consecutive_unknown_count'] = progress.get('consecutive_unknown_count', 0) + 1
            print(f"[串行] ★ 连续 unknown 计数: {progress['consecutive_unknown_count']}/{MAX_CONSECUTIVE_UNKNOWN}")

            print(f"[串行] ★ 该岗位(jobId={jid})已批未确认成功，已登记; 页面恢复后可用 "
                  f"--step rebind --job-id {jid} 重新定位补投")
            if progress['consecutive_unknown_count'] >= MAX_CONSECUTIVE_UNKNOWN:
                print(f"[串行] ★★★ 连续 {MAX_CONSECUTIVE_UNKNOWN} 次投递结果 unknown，疑似每日上限或页面异常，熔断停止 ★★★")
                progress['target_met'] = target_check['target_met']

                _halt('consecutive_unknown',
                      f"连续{MAX_CONSECUTIVE_UNKNOWN}次投递结果unknown，疑似每日上限", progress)
                print(f"[串行] ★ 自动生成投递汇总...")
                step_finish(open_after=True)
                return True
        else:

            progress['consecutive_unknown_count'] = 0

        if target_check["target_met"]:
            print(f"\n[串行] ★★★ 今日投递目标 {_eff_target()} 份已达成！★★★")
            progress['target_met'] = True




            _left_skipped = _backfill_unprocessed_as_skipped(
                jobs, progress, 'target_reached', exclude_index=index)
            _halt_detail = (f"今日已投递 {target_check.get('today_count', DAILY_TARGET)} 份"
                            f"，达成日目标 {_eff_target()}"
                            f"（累计去重 {target_check.get('cumulative', '?')} 份）")
            if _left_skipped:
                _halt_detail += f"，本轮剩余 {_left_skipped} 条未投递已记为跳过"
                print(f"[串行] · 本轮剩余 {_left_skipped} 条未处理岗位已补记为 skipped（未投递），计入汇总")

            _halt('target_reached', _halt_detail, progress, fatal=False)

            if index not in progress.get('processed', []):
                progress.setdefault('processed', []).append(index)
            progress.setdefault('results', []).append(result_entry)
            _append_recent_result(result_entry)
            save_serial_progress(progress)
            if os.path.exists(DECISION_FILE):
                _clear_decision_file()

            print(f"[串行] ★ 自动生成投递汇总...")
            step_finish(open_after=True)
            return True

    elif decision == 'REJECT':

        print(f"[串行] 跳过: {title}")
        result_entry['deliver_status'] = 'skipped'
    else:
        print(f"ERROR: 无效决策 '{decision}'，必须是 APPROVE 或 REJECT")
        return False


    if index not in progress.get('processed', []):
        progress.setdefault('processed', []).append(index)
    progress.setdefault('results', []).append(result_entry)
    _append_recent_result(result_entry)
    save_serial_progress(progress)


    _clear_decision_file(index)

    print(f"[串行] ✓ 第{index}条处理完成")




    refresh_summary_and_open(open_after=False)





    try:
        _tgt_live = bool(check_delivery_target(PROGRESS_FILE, quiet=True).get('target_met'))
    except Exception:
        _tgt_live = False
    if _tgt_live:
        print(f"[串行] ★ 今日投递目标已达成")
        print(f"[串行] ★ 下一步: python serial_loop.py --step finish")
    else:



        _next_idx = _next_pending_index(jobs, progress.get('processed', []))
        if _next_idx is not None:
            if _next_idx != index:
                print(f"[串行] 本批仍有未处理岗位: 第{_next_idx}条"
                      f"（已处理 {len(set(progress.get('processed', [])))}/{len(jobs)}）")

            if progress.get('current_index') != _next_idx:
                progress['current_index'] = _next_idx
                try:
                    save_serial_progress(progress)
                except Exception:
                    pass
            print(f"[串行] 下一条: python serial_loop.py --step read --index {_next_idx}")
        else:

            print(f"[串行] ★ 本批{len(jobs)}条已全部处理完毕！")
            if is_exhausted():

                print(f"[串行] ★ 当前页面已穷尽")
                print(f"[串行] ★ 下一步: python serial_loop.py --step evolve")
            else:

                print(f"[串行] ★ 当前页面还有更多岗位可加载")
                print(f"[串行] ★ 下一步: python serial_loop.py --step next-batch")

    return True






def _as_int_or_none(x):

    try:
        return int(x)
    except (TypeError, ValueError):
        return None


def step_reset_failed(include_terminal=False, include_skipped=False):













    ts = time.strftime("%Y%m%d_%H%M%S")
    archive_path = os.path.join(WORK_DIR, f"failed_archive_{ts}.json")
    archive = {"archived_at": ts, "include_terminal": include_terminal,
               "include_skipped": include_skipped,
               "stream_failed": [], "serial_results": [], "skipped_results": []}
    cleared_stream = 0
    kept_terminal = 0
    cleared_serial = 0
    cleared_skipped = 0


    pm = ProgressManager(PROGRESS_FILE)
    pm.load()
    failed = list(pm.data.get('failed', []) or [])
    archive["stream_failed"] = failed
    keep = []
    for j in failed:
        text = " ".join(str(j.get(k) or "") for k in ("reason", "detail", "deliver_detail"))
        if not include_terminal and _is_terminal_fail(text):
            keep.append(j)
            kept_terminal += 1
        else:
            cleared_stream += 1





    progress, _damaged = _load_serial_progress_checked()
    if _damaged:
        print("[清理] serial_progress 台账损坏，已中止（台账未做任何修改，请先修复或删除该文件后重试）")
        return False
    new_results = []
    cleared_skip_idx = set()
    for r in (progress.get('results', []) or []):
        ds = str(r.get('deliver_status') or '').lower()
        if ds in ("fail", "failed", "error"):
            text = " ".join(str(r.get(k) or "") for k in
                            ("deliver_detail", "reason", "deliver_status"))
            if include_terminal or not _is_terminal_fail(text):
                archive["serial_results"].append(r)
                cleared_serial += 1
                continue



        if ds == "skipped" and include_skipped:
            archive["skipped_results"].append(r)
            cleared_skipped += 1
            try:
                cleared_skip_idx.add(int(r.get('index')))
            except (TypeError, ValueError):
                pass
            continue
        new_results.append(r)



    try:
        atomic_dump_json(archive_path, archive, indent=2)
    except Exception as e:
        print(f"[清理] 归档写入失败，已中止（台账未做任何修改，可重试）: {e}")
        return False


    try:
        pm.data['failed'] = keep
        pm.save()
    except Exception as e:
        print(f"[清理] stream_progress 写回失败（归档已留证，可重跑本步骤收敛）: {e}")
        return False
    try:
        progress['results'] = new_results
        if cleared_skip_idx:


            _still = set()
            for _r in new_results:
                try:
                    _still.add(int(_r.get('index')))
                except (TypeError, ValueError):
                    pass
            _keep_processed = []
            for _i in (progress.get('processed') or []):
                try:
                    _ii = int(_i)
                except (TypeError, ValueError):
                    _keep_processed.append(_i)
                    continue
                if _ii in cleared_skip_idx and _ii not in _still:
                    continue
                _keep_processed.append(_i)
            progress['processed'] = _keep_processed
            _bf = progress.get(SKIPPED_BACKFILL_KEY)
            if isinstance(_bf, dict):
                _left = [x for x in (_bf.get('indexes') or [])
                         if _as_int_or_none(x) not in cleared_skip_idx]
                if _left:
                    _bf['indexes'] = _left
                    _bf['count'] = len(_left)
                else:
                    progress.pop(SKIPPED_BACKFILL_KEY, None)
        save_serial_progress(progress)
    except Exception as e:
        print(f"[清理] serial_progress 写回失败（归档已留证，可重跑本步骤收敛）: {e}")
        return False

    invalidate_delivered_cache()

    print("[清理] ═══ 失败记录已归档并清除 ═══")
    print(f"[清理] 归档: {archive_path}")
    print(f"[清理] 清除 stream_progress {cleared_stream} 条 / serial_progress {cleared_serial} 条")
    if cleared_skipped:
        print(f"[清理] 清回停机补记的 skipped {cleared_skipped} 条"
              f"（已从 results 归档并从 processed 移除，这些岗位重新成为候选）")
    elif include_skipped:
        print("[清理] 没有停机补记的 skipped 记录可清")
    if kept_terminal:
        print(f"[清理] 保留终止态失败 {kept_terminal} 条（重复投递/上限类，重投会撞风控）")
    print(f"[清理] 范围: {'全部失败' if include_terminal else '仅可重试失败'}"
          f"{' + 停机补记 skipped' if include_skipped else ''}")
    print(f"[清理] 已投递成功记录未受影响")
    print(f"[清理] 下一步: python serial_loop.py --step next-batch")
    return True


def _restore_target_page(attempts=3):





    from scripts import webbridge_client as wb
    try:
        target = wb.get_target_tab() or ''
    except Exception:
        target = ''
    if not target:
        return False
    for _i in range(max(1, attempts)):
        try:
            cur = wb.current_url() or ''
        except Exception:
            cur = ''
        if cur and wb.same_page(cur, target):
            return True
        try:
            wb.navigate(target, wait_range=(3, 5))
        except Exception as _e:
            print(f'[归位] 第{_i + 1}次回目标页失败: {_e}')
        try:
            if wb.same_page(wb.current_url() or '', target):
                print('[归位] 已回到台账目标页')
                return True
        except Exception:
            pass
    print('[归位] ⚠ 未能自动回到台账目标页，下一次 read 会走漂移自愈')
    return False











SUMMARY_HTML_NAME = "投递汇总.html"
OPEN_SUMMARY_TIMEOUT = 15.0
SUMMARY_OPEN_STATE_NAME = "summary_open_state.json"


def summary_report_path():

    return os.path.join(WORK_DIR, SUMMARY_HTML_NAME)


def summary_open_state_path():

    return os.path.join(WORK_DIR, SUMMARY_OPEN_STATE_NAME)


def summary_open_flag_path(round_key):

    return os.path.join(WORK_DIR, "summary_open_%s.flag" % round_key)


def _new_round_key():






    now = time.time()
    return "%s-%06d-%s" % (time.strftime("%Y%m%d%H%M%S", time.localtime(now)),
                           int(now * 1000000) % 1000000, os.urandom(6).hex())


def _clear_summary_open_flags():





    prefix, suffix = "summary_open_", ".flag"
    try:
        names = os.listdir(WORK_DIR)
    except Exception:
        return 0
    removed = 0
    for name in names:
        if not (name.startswith(prefix) and name.endswith(suffix)):
            continue
        path = os.path.join(WORK_DIR, name)
        if not os.path.isfile(path):
            continue
        try:
            os.remove(path)
            removed += 1
        except Exception:
            pass
    return removed


def load_summary_open_state():

    data = atomic_load_json(summary_open_state_path(), default=None,
                            label="summary_open_state")
    return data if isinstance(data, dict) else {}


def _save_summary_open_state(state):

    try:
        atomic_dump_json(summary_open_state_path(), state, indent=2)
        return True
    except Exception as e:
        print(f"[汇总] ⚠ 轮次状态写入失败: {e}（不影响投递结果）")
        return False


def reset_summary_open_state():







    key = _new_round_key()
    _save_summary_open_state({"round_key": key, "opened": False, "opened_at": "",
                              "opened_ok": None, "opened_detail": ""})
    _clear_summary_open_flags()
    return key


def current_round_key():

    state = load_summary_open_state()
    key = str(state.get("round_key") or "").strip()
    if key:
        return key
    return reset_summary_open_state()


def summary_opened_in_round(round_key=None):

    key = round_key or current_round_key()
    state = load_summary_open_state()
    if str(state.get("round_key") or "").strip() != key:
        return False
    return bool(state.get("opened"))


def _claim_summary_open(round_key):

    try:
        fd = os.open(summary_open_flag_path(round_key),
                     os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    except FileExistsError:
        return False
    except Exception as e:

        print(f"[汇总] ⚠ 轮次占位文件不可写: {e}（改用状态文件判重）")
        return True
    try:
        os.write(fd, ("%s\n" % time.strftime("%Y-%m-%d %H:%M:%S")).encode("utf-8"))
    except Exception:
        pass
    finally:
        try:
            os.close(fd)
        except Exception:
            pass
    return True


def _open_summary_command(path, os_name=None):

    os_name = os.name if os_name is None else os_name
    if os_name == 'nt':

        return ['cmd', '/c', 'start', '', path]
    if sys.platform == 'darwin':
        return ['open', path]
    return ['xdg-open', path]


def open_summary_html(path=None, timeout=None, popen=None):





    path = path or summary_report_path()
    try:
        timeout = OPEN_SUMMARY_TIMEOUT if timeout is None else float(timeout)
    except Exception:
        timeout = OPEN_SUMMARY_TIMEOUT
    if os.getenv('BOSS_NO_AUTO_OPEN') == '1':
        return False, '自动打开已关闭（BOSS_NO_AUTO_OPEN=1）'
    if not path or not os.path.exists(path):
        return False, f'汇总页不存在: {path}'
    launcher = popen or subprocess.Popen
    cmd = _open_summary_command(path)
    try:
        proc = launcher(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except FileNotFoundError:
        return False, '未找到可用的默认打开程序'
    except Exception as e:
        return False, f'启动默认程序失败: {e}'
    try:
        proc.wait(timeout=timeout)
        rc = getattr(proc, 'returncode', 0)
        if rc not in (0, None):
            return False, f'默认程序返回码 {rc}'
        return True, '已用系统默认程序打开'
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
        except Exception:
            pass
        return False, f'打开超时（>{timeout:g}s），已放弃等待，不影响投递'
    except Exception as e:
        return False, f'打开异常: {e}'


def open_summary_once(path=None, timeout=None, popen=None):





    if os.getenv('BOSS_NO_AUTO_OPEN') == '1':
        return False, '自动打开已关闭（BOSS_NO_AUTO_OPEN=1）'
    try:
        key = current_round_key()
    except Exception as e:
        print(f"[汇总] ⚠ 轮次状态不可用: {e}（不影响投递结果）")
        return False, f'轮次状态不可用: {e}'
    if summary_opened_in_round(key):
        return False, '本轮已打开过汇总页，跳过重复打开'
    if not _claim_summary_open(key):
        return False, '本轮已由其它结束路径打开过，跳过重复打开'
    ok, detail = open_summary_html(path=path, timeout=timeout, popen=popen)
    state = load_summary_open_state()
    if str(state.get("round_key") or "").strip() == key:
        state["opened"] = True
        state["opened_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        state["opened_ok"] = bool(ok)
        state["opened_detail"] = str(detail or "")
        _save_summary_open_state(state)
    return ok, detail


def _reopen_round_after_finish():





    try:
        if summary_opened_in_round():
            reset_summary_open_state()
    except Exception:
        pass


def _open_summary_after_write(path=None, timeout=None):

    try:
        ok, detail = open_summary_once(path=path, timeout=timeout)
    except Exception as e:
        print(f"[汇总] ⚠ 打开汇总页异常: {e}（不影响投递结果）")
        return False
    if ok:
        print(f"[汇总] ★ 已用默认浏览器打开投递汇总页（本轮仅此一次）")
    elif '跳过重复打开' in str(detail):
        print(f"[汇总] · {detail}（本轮只弹一次）")
    else:
        print(f"[汇总] ⚠ 汇总页未自动打开: {detail}（不影响投递结果）")
    return ok


def _wait_summary_written(path, timeout=1.0):

    deadline = time.time() + max(0.0, float(timeout))
    while True:
        try:
            if os.path.exists(path) and os.path.getsize(path) > 0:
                return True
        except Exception:
            pass
        if time.time() >= deadline:
            return False
        time.sleep(0.05)


def refresh_summary_and_open(open_after=False, timeout=None, verbose=True):






    path = summary_report_path()
    if not open_after:

        _reopen_round_after_finish()
    try:
        snap = ent.status_snapshot()
        result = build_report(progress_file=PROGRESS_FILE, output_path=path,
                              entitlement_info=snap)
    except Exception as e:
        print(f"[汇总] ⚠ 重建失败: {e}（不影响投递结果）")
        return False
    if not result:
        print(f"[汇总] ⚠ 重建未产出汇总页（不影响投递结果）")
        return False
    if verbose:
        print(f"[汇总] ★ 已更新投递汇总: {path}")
    if not open_after:
        return True
    if not _wait_summary_written(path):
        print(f"[汇总] ⚠ 汇总页尚未落盘，跳过打开（不影响投递结果）")
        return True
    _open_summary_after_write(path, timeout=timeout)
    return True


def step_finish(open_after=True):







    print("[完成] ═══ 生成投递汇报 ═══")







    output_path = os.path.join(WORK_DIR, "投递汇总.html")
    snap = ent.status_snapshot()
    result = build_report(progress_file=PROGRESS_FILE, output_path=output_path,
                          entitlement_info=snap)

    if result:
        _FINISH_DONE['v'] = True
        print(f"\n[完成] ★ 投递汇总已就绪（路径见上）")




        if open_after and _wait_summary_written(output_path):
            _open_summary_after_write(output_path)
        print(f"[完成] ★ 投递流程结束")
        print(f"[完成] 授权状态: {snap['title']}；{ent.activation_hint(snap)}")
        if snap["wechat_id"]:
            print(f"[完成] 联系方式: {snap['wechat_id']}")


        target_check = check_delivery_target(PROGRESS_FILE, quiet=True)
        page_state = load_page_state()
        batch_state = get_state()

        print(f"\n{'='*60}")
        print(f"最终统计")
        print(f"{'='*60}")
        print(f"日目标: {_eff_target()} 份（当天口径）")
        print(f"今日投递: {target_check.get('today_count', 0)} 份")
        print(f"累计去重成功: {target_check.get('cumulative', 0)} 份")
        print(f"今日达标: {'是' if target_check['target_met'] else '否'}")
        print(f"处理页面数: {page_state.get('pages_processed', 0)}")
        print(f"已尝试关键词: {len(page_state.get('tried_keywords', []))} 个")


        _ky = page_state.get('keyword_yield') or {}
        _extract_sum = 0
        _deliverable_sum = 0
        if isinstance(_ky, dict):
            for _v in _ky.values():
                _extract_sum += int((_v or {}).get('total', 0) or 0)
                _deliverable_sum += int((_v or {}).get('deliverable', 0) or 0)
        if _extract_sum <= 0:
            _extract_sum = batch_state.get('total_extracted', 0)
        print(f"本次运行提取岗位: {_extract_sum} 条" + (f"（规则层可投 {_deliverable_sum} 条）" if _deliverable_sum else ""))
        print(f"总滚动次数: {batch_state.get('total_scrolls', 0)} 次")


        progress = load_serial_progress()


        _skip_recs = [_r for _r in (progress.get('results') or [])
                      if isinstance(_r, dict)
                      and str(_r.get('deliver_status') or '').strip().lower() == 'skipped']
        _skip_bf = progress.get(SKIPPED_BACKFILL_KEY) or {}
        _skip_bf_n = int(_skip_bf.get('count') or 0)
        print(f"已跳过/未投递: {len(_skip_recs)} 条"
              + (f"（其中本轮停机补记 {_skip_bf_n} 条）" if _skip_bf_n else ""))

        if progress.get('stop_reason'):
            print(f"停机原因码: {progress['stop_reason']}")
            print(f"停止原因: {stop_describe(progress['stop_reason'], progress.get('stop_detail', ''))}")
            _hint = stop_hint(progress['stop_reason'])
            if _hint:
                print(f"处置建议: {_hint}")
        elif progress.get('fatal_stop'):
            print(f"停止原因: 致命错误 - {progress.get('fatal_reason', '')}")
        elif progress.get('target_met'):

            try:
                _live = check_delivery_target(PROGRESS_FILE, quiet=True)
                _txt = (f"今日投递目标达成（今日 {_live.get('today_count', 0)} 份"
                        f" / 日目标 {_live.get('target', DAILY_TARGET)} 份）"
                        if _live.get('target_met') else
                        f"上次运行记录目标达成（快照），今日尚未达标"
                        f"（今日 {_live.get('today_count', 0)} 份"
                        f" / 日目标 {_live.get('target', DAILY_TARGET)} 份）")
            except Exception:
                _txt = "投递目标达成"
            print(f"停止原因: {_txt}")
        else:

            try:
                _live_t = check_delivery_target(PROGRESS_FILE, quiet=True)
                _tc = _live_t.get('today_count', 0)
                _tg = _live_t.get('target', DAILY_TARGET)
                _pp = atomic_load_json(PAGE_PROBE, default=None, label="page_probe") or {}
                _pl = _pp.get('live') or {}
                _pd = _pp.get('disk') or {}
                _ratio = float(_pl.get('scroll_ratio') or 0) * 100
                _exhausted = bool(_pd.get('batch_state_exhausted'))
                _line = (f"本轮结束：今日 {_tc}/{_tg} 份"
                         + ("已达标" if _tg and _tc >= _tg else "未达标")
                         + f"；页面已滚 {_ratio:.0f}%"
                         + ("，队列已穷尽" if _exhausted else "，队列未穷尽、仍有剩余岗位"))
                if _pp.get('reason'):
                    _line += f"；现场：{_pp.get('reason')}"
            except Exception as _e:
                _line = f"本轮结束：无停机原因码，且现场状态读取失败（{_e}），无法确认是主动结束还是页面穷尽"
            print(f"停止原因: {_line}")


        _finalize_run_artifacts()

        print(f"{'='*60}")
    else:
        print("[完成] ERROR: 汇报生成失败")

    return result is not None







def _runtime_params_lines():





    lines = []
    try:
        _gate = decision_schema.gate_mode()
    except Exception:
        _gate = 'unknown'
    _gate_txt = {'off': 'off（不写审计，只做投递）',
                 'shadow': 'shadow（写审计，不改判）',
                 'enforce': 'enforce（审计不通过强制拒绝）'}.get(_gate, str(_gate))
    lines.append(f"取证门      : {_gate_txt}")

    try:
        from scripts.profile_loader import get_profile as _gp
        _prof = _gp() or {}
    except Exception:
        _prof = {}
    _ep = _prof.get('evidence_poll') if isinstance(_prof.get('evidence_poll'), dict) else {}


    try:
        from scripts.deliver_engine import _DEFAULT_EVIDENCE_POLL as _EP_DEF
    except Exception:
        _EP_DEF = {"enabled": True, "rounds": 6, "interval": 0.8}
    _ep_on = _ep.get('enabled', '默认开')
    _ep_rounds = _ep.get('rounds', _EP_DEF.get('rounds'))
    _ep_iv = _ep.get('interval', _EP_DEF.get('interval'))
    lines.append(f"证据复采    : {_ep_on} | 轮次 {_ep_rounds} | 间隔 {_ep_iv}s")
    _pc = _prof.get('pacing') if isinstance(_prof.get('pacing'), dict) else {}
    lines.append(f"投递节奏    : {_pc.get('enabled', '默认开')} | "
                 f"间隔 {_pc.get('min_gap', '默认4')}~{_pc.get('max_gap', '默认9')}s | "
                 f"连投 {_pc.get('burst', '默认10')} 份长休")
    return lines

def _stop_block_lines(progress, target_check):







    lines = []
    code = progress.get('stop_reason')
    if not code:
        return lines
    stale = False
    if code == 'target_reached':
        try:
            stale = not target_check.get('target_met')
        except Exception:
            stale = False
    lines.append("│")
    if stale:
        lines.append("├─ ⛔ 历史停机记录（已失效）──────────────")
        lines.append(f"│ 原因码: {code}  · 该记录来自上一次运行，当日口径已重置")
        lines.append(f"│ 当前: 今日已投递 {target_check.get('today_count', 0)} 份"
                     f" / 日目标 {DAILY_TARGET} 份，未达标，可直接继续")
        lines.append("│ 继续: python serial_loop.py --step next-batch（或 --step init 重置批次）")
        return lines
    lines.append("├─ ⛔ 停机状态 ────────────────────────────")
    lines.append(f"│ 原因码: {code}")

    lines.append(f"│ 说明: {stop_describe(code, progress.get('stop_detail', ''))}")
    hint = stop_hint(code)
    if hint:
        lines.append(f"│ 建议: {hint}")
    if stop_is_manual(code):
        lines.append("│ 清除标记: python serial_loop.py --step init --ack-risk")
    return lines


def step_status():

    snap = ent.status_snapshot()
    progress = load_serial_progress()
    jobs = load_jobs() or []
    batch_state = get_state()
    page_state = load_page_state()
    target_check = check_delivery_target(PROGRESS_FILE)

    _stats = stats_core.compute(WORK_DIR)


    stats_core.save_unified(_stats, WORK_DIR)
    _cum = _stats["cumulative"]
    _ses = _stats["session"]

    total = len(jobs)
    current = progress.get('current_index', 0)
    processed = progress.get('processed', [])
    results = progress.get('results', [])

    approved = [r for r in results if r.get('decision') == 'APPROVE']
    rejected = [r for r in results if r.get('decision') == 'REJECT']
    delivered = [r for r in approved if r.get('deliver_status') == 'success']

    print(f"{'='*60}")
    print(f"v5.0 三层循环进度")
    print(f"{'='*60}")
    print(f"授权        : {snap['title']}（{snap['mode']}）")
    for _line in _runtime_params_lines():
        print(_line)
    print(f"适配数据      : {snap['plan_version'] or '未加载'}  来源 {snap['plan_source']}")
    _free_note = f"免费额度    : 今天 {snap['free_used_today']}/{snap['free_limit']} 份"
    try:
        _tj = stats_core.compute(WORK_DIR).get('today', {}) or {}
        _eff_today = int(_tj.get('success_effective', _tj.get('success') or 0))
        if int(snap.get('free_used_today') or 0) != _eff_today:
            _free_note += f"（授权侧计数；本地有效 {_eff_today} 份）"
    except Exception:
        pass
    print(_free_note + f"  首日 {snap['free_first_day']}")
    if snap["wechat_id"]:
        print(f"联系方式    : {snap['wechat_id']}")


    print(f"\n┌─ 外层循环 (页面级) ──────────────────────")
    print(f"│ 页面类型: {page_state.get('page_type', '?')}")
    print(f"│ 当前关键词: {page_state.get('current_keyword', '(推荐页)')}")
    print(f"│ 已处理页面: {page_state.get('pages_processed', 0)}")
    print(f"│ 已尝试关键词: {len(page_state.get('tried_keywords', []))} 个")
    print(f"│ 进化关键词: {len(page_state.get('evolved_keywords', []))} 个")


    print(f"│")
    print(f"├─ 中层循环 (分批级) ──────────────────────")
    print(f"│ 当前批次: 第{batch_state.get('batch_num', 0)}批")
    print(f"│ 页面总卡片: {batch_state.get('total_cards', 0)}")
    print(f"│ 累计提取: {batch_state.get('total_extracted', 0)}")
    print(f"│ 累计滚动: {batch_state.get('total_scrolls', 0)}次")
    print(f"│ 穷尽: {batch_state.get('exhausted', False)} ({batch_state.get('exhaust_reason', '')})")


    print(f"│")
    print(f"├─ 内层循环 (岗位级) ──────────────────────")


    _done_set = set()
    for _x in (processed or []):
        try:
            _done_set.add(int(_x))
        except (TypeError, ValueError):
            continue
    _rule_skipped = 0
    _pending = 0
    for _i, _j in enumerate(jobs or [], start=1):
        _j = _j or {}
        if _i in _done_set:
            continue
        if _j.get('skip'):
            _rule_skipped += 1
            continue
        _pending += 1
    print(f"│ jd_to_read.json: 队列 {total} 条（待处理 {_pending} / 已处理 {len(_done_set)}"
          + (f" / 规则排除未决 {_rule_skipped}" if _rule_skipped else "") + "）")
    print(f"│ 当前处理: 第{current}条")
    print(f"│ 已处理: {len(processed)}")
    print(f"│   APPROVE: {len(approved)}")
    _rej_rule = sum(1 for r in rejected
                    if str(r.get('reason', '')).startswith(('规则排除', '规则拦截'))
                    or '重复投递' in str(r.get('reason', '')))
    _rej_sem = len(rejected) - _rej_rule
    print(f"│   REJECT: {len(rejected)}（规则层自动排除 {_rej_rule} / 语义层判定拒绝 {_rej_sem}）")
    print(f"│   本次会话投递成功: {_ses['success']}")
    print(f"│ 剩余待处理: {_pending + _rule_skipped}"
          + (f"（其中 {_rule_skipped} 条已被规则排除，只需 decide 记账）"
             if _rule_skipped else ""))


    print(f"│")
    print(f"├─ 投递目标 ──────────────────────────────")
    _today = _stats.get('today') or {}
    print(f"│ 日目标: {target_check['target']} 份（当天口径，跨天自动归零）")

    try:
        from scripts.profile_loader import get_daily_extra as _gde, DAILY_TARGET as _base_tgt
        _extra = _gde()
    except Exception:
        _extra, _base_tgt = 0, target_check['target']
    if _extra:
        print(f"│ 临时配额: {_extra:+d} 份（基础 {_base_tgt} 份；只今天有效，次日自动失效）")
        print(f"│   清除: python serial_loop.py --step init --extra 0")
    print(f"│ 今日已投递: {_today.get('success_effective', _today.get('success', 0))} 份  <- 与 投递汇总.html 同源（不看授权侧计数）")
    print(f"│ 今日剩余: {target_check['remaining']} 份")
    print(f"│ 今日达标: {'是' if target_check['target_met'] else '否'}")
    print(f"│ 累计去重成功: {_cum['success']} 份  <- 与 投递汇总.html 同源")
    print(f"│ 本次会话: {_ses['success']} 份")
    print(f"│ 失败(累计): {_cum['failed']} 份")
    print(f"│ 排除(累计): {_cum['rejected']} 份")
    if _today.get('undated_success'):
        print(f"│ 说明: 另有 {_today['undated_success']} 条历史成功记录无投递时间戳，"
              f"不计入今日（仅升级前的旧数据会这样）")
    if _stats['conflicts']:
        print(f"│ 口径提示: {_stats['conflicts']} 条在两源状态冲突，已按 success>failed 取优")
    print(f"│ 统一台账: {stats_core.UNIFIED_FILE}")
    if progress.get('stop_reason'):
        for _line in _stop_block_lines(progress, target_check):
            print(_line)
    elif progress.get('fatal_stop'):
        print(f"│")
        print(f"├─ ⚠ 停止状态 ────────────────────────────")
        print(f"│ 致命停止: {progress.get('fatal_reason', '')}")
    elif target_check.get('target_met'):
        print(f"│")
        print(f"├─ ★ 今日目标达成 ────────────────────────")


        if os.path.exists(os.path.join(WORK_DIR, "投递汇总.html")):
            print(f"│ 汇总已生成（_work/投递汇总.html）；如需追加份数: --step init --extra N")
        else:
            print(f"│ 运行 --step finish 生成汇报")

    print(f"└───────────────────────────────────────────")



    _rows, _recent_total = _recent_result_rows(results)
    if _rows:
        print(f"\n最近{len(_rows)}条结果（滚存共 {_recent_total} 条）:")
        for _line in _rows:
            print(_line)


    print(f"\n★ 现场断点状态（只读探测，不代表磁盘快照）:")
    try:
        _sp = probe_page_state(quiet=True)
    except Exception as _e:
        _sp = {"verdict": "HALT_LIVE_UNREADABLE", "reason": f"探测异常: {_e}"}
    _sv = str(_sp.get("verdict") or "?")
    _sl = _sp.get("live") or {}
    _sd = _sp.get("disk") or {}
    print(f"  结论: {_sv}（{_VERDICT_LABEL.get(_sv, '未知')}）")
    if _sp.get("reason"):
        print(f"  依据: {_sp.get('reason')}")
    print(f"  现场: top={_sl.get('scrollY')}/{_sl.get('max_scroll')}"
          f"（{int(float(_sl.get('scroll_ratio') or 0) * 100)}%）"
          f" DOM卡={_sl.get('dom_cards')} 可识别jobId={_sl.get('live_job_ids')}")
    print(f"  台账: 窗口 {_sd.get('window_cards')}/{_sd.get('pool_target')} 个"
          f"，队列{'同代' if _sd.get('epoch_ok') else '不同代/缺失'}"
          f"，断点 {_sd.get('current_index')}/{_sd.get('total')}")
    if _sd.get("batch_state_exhausted"):
        _etag = "（过期快照，应以现场为准）" if _sp.get("stale_exhaust_ignored") else ""
        print(f"  磁盘 exhausted: {_sd.get('batch_state_exhaust_reason') or '?'}{_etag}")
    print(f"  ★ 处置: {_VERDICT_ADVICE.get(_sv, '先人工确认后继续')}")

    print(f"\n★ 下一步建议:")
    if progress.get('fatal_stop'):
        print(f"  python serial_loop.py --step finish")
    elif target_check.get('target_met'):


        if os.path.exists(os.path.join(WORK_DIR, "投递汇总.html")):
            print(f"  今日已收工，汇总见 _work/投递汇总.html")
            print(f"  若要继续追加份数: python serial_loop.py --step init --extra N")
        else:
            print(f"  python serial_loop.py --step finish")
    elif total == 0:
        if is_exhausted():
            print(f"  python serial_loop.py --step evolve")
        else:
            print(f"  python serial_loop.py --step next-batch")
    elif _next_pending_index(jobs, processed) is not None:
        print(f"  python serial_loop.py --step read --index "
              f"{_next_pending_index(jobs, processed)}")
    else:

        if is_exhausted():
            print(f"  python serial_loop.py --step evolve")
        else:
            print(f"  python serial_loop.py --step next-batch")






def step_doctor(tabs=False):






    from scripts.webbridge_client import (list_zhipin_tabs as _lz, current_url as _cur,
                                          same_page as _sp, get_target_tab as _gtt,
                                          extract_jobs as _extract_jobs)

    print("[诊断] ═══ BOSS 标签页一致性检查 ═══")
    target = _gtt()
    cur_url = _cur()
    print(f"[诊断] session={SESSION}")
    print(f"[诊断] 台账登记的目标页: {target or '（空, 未登记或已过期）'}")
    print(f"[诊断] 当前活动页 URL: {cur_url[:120]}")
    _cur_same = bool(target) and _sp(cur_url, target)
    print(f"[诊断] 当前活动页与台账是否同页: {'是' if _cur_same else '否'}")
    print("")

    if not tabs:

        if not target:
            print("[诊断] ⚠ 台账无目标页, 各入口的 tab 一致性校验此刻不会生效, 建议先跑 init 重建")
        elif not _cur_same:
            print("[诊断] ⚠ 活动页已漂移(tab_drift), next-batch/read/decide/deliver 会被停机保护拦下")
            print("[诊断]   需要清理请重跑 init: python scripts/serial_loop.py --step init")
        else:
            print("[诊断] 台账与活动页一致")
        print("[诊断] 需要逐个标签页明细(tabId/url/同页/卡片数)请加 --tabs")
        return _cur_same if target else False

    zips = _lz()
    if not zips:
        print("[诊断] 未发现本 session 内的 BOSS 标签页")
        return True

    print(f"[诊断] session 内共发现 {len(zips)} 个 BOSS 标签页:")


    _active_cards = _extract_jobs(session=SESSION)
    _active_card_num = len(_active_cards) if _active_cards else 0
    same_count = 0
    diff_list = []
    for t in zips:
        tid = str(t.get("tabId", ""))
        url = str(t.get("url", "") or "")
        is_same = _sp(url, target)

        card_num = _active_card_num if (cur_url and _sp(url, cur_url)) else "?"
        on_page = "同页" if is_same else "异页"
        if is_same:
            same_count += 1
        else:
            diff_list.append((tid, url, card_num))
        print(f"  [{on_page}] tabId={tid} | url={url[:80]} | 卡片数={card_num}")

    print("")
    print(f"[诊断] 结论: 与台账登记的同页 {same_count}/{len(zips)}, 异页 {len(diff_list)} 个")
    if diff_list:
        print(f"[诊断] ★ 异页标签页 {len(diff_list)} 个, 可能导致 evaluate/click/read 落到别的页。")
        print("[诊断]   诊断命令不自动关闭标签页, 需要清理请重跑 init（会按台账目标页幂等清理残留 BOSS 页）:")
        print("    python scripts/serial_loop.py --step init")
        return False
    return True







SUMMARY_MIN_GAP = 600



_FINISH_DONE = {'v': False}

def _ensure_finish_on_exit():









    import os as _os
    import json as _json
    if _FINISH_DONE.get('v'):
        return
    try:
        progress_file = _os.path.join(WORK_DIR, 'stream_progress.json')
        report_file = _os.path.join(WORK_DIR, '投递汇总.html')
        if not _os.path.exists(progress_file):
            return
        with open(progress_file, 'r', encoding='utf-8-sig') as f:
            data = _json.load(f)
        has_records = bool(data.get('delivered') or data.get('failed'))
        if not has_records:
            return
        if not _os.path.exists(report_file):
            print("[收尾] ═══ 自动生成投递汇总（atexit 兜底） ═══")
            build_report(progress_file, report_file)
            return
        if _os.getenv('BOSS_FORCE_SUMMARY') == '1':
            build_report(progress_file, report_file)
            return
        gap = _os.path.getmtime(progress_file) - _os.path.getmtime(report_file)
        if gap > SUMMARY_MIN_GAP:
            print("[收尾] ═══ 自动生成投递汇总（本轮进度已明显变化） ═══")
            build_report(progress_file, report_file)
        elif gap < 0:


            print("[收尾] 汇总页已是最新（本次运行已生成）")
        else:
            print("[收尾] 汇总页保持上一版（节流），最终版请执行 --step finish")
    except Exception:
        pass

def main():
    atexit.register(_ensure_finish_on_exit)
    parser = argparse.ArgumentParser(
        description="★v5.0 三层嵌套循环主控制器",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
三层循环命令体系:
  外层 (页面级):
    --step init                    检查环境+导航推荐页 (开始)
    --step evolve                  页面穷尽→AI评估→新关键词
    --step navigate-search --kw X  导航到搜索结果页
    --step add-keyword --kw X      添加AI生成的新关键词

  中层 (分批级):
    --step next-batch              滚动加载下一批50条

  内层 (岗位级):
    --step read --index N          读第N条JD
    --step write-decision --decision APPROVE/REJECT [--reason "理由"]
                                    AI 覆写 decision.json (原子写: 先写临时文件再整体替换, 中断不会留半截)
    --step decide --index N        执行AI决策+检查目标

  终止:
    --step finish                  生成HTML汇报 + 授权状态 + 联系方式区
    --step status                  查看三层完整进度 + 授权状态

激活（独立 CLI，不在本控制器内）:
    python scripts/entitlement.py --activate <CODE>
    python scripts/entitlement.py --status
    python scripts/cloud_client.py --sync
        """)

    try:
        from scripts import selfcheck as _sc
        _sc.assert_clean()
    except Exception as _e:
        print(f"[自检] ⚠ {_e}")




    try:
        _ar = cc.auto_sync_if_stale()
        if _ar.get("changed"):
            print(f"[适配数据] 云端已更新 {_ar['from']} → {_ar['to']}")
    except Exception:
        pass

    parser.add_argument("--step", required=True,
                        choices=['init', 'next-batch', 'build-queue', 'read', 'write-decision',
                                 'decide', 'evolve', 'navigate-search', 'add-keyword',
                                 'finish', 'status', 'reset-failed', 'doctor', 'probe',
                                 'orphan-scan', 'rebind',
                                 'finalize'],
                        help="执行步骤 (reset-failed: 归档并清除失败记录; "
                             "doctor [--tabs]: B方案诊断; probe: 只读探测断点现场状态; "
                             "orphan-scan: 盘点已批未投成功的孤儿岗位; "
                             "rebind --job-id X: 按 jobId 在当前队列重新定位以补投; "
                             "finalize: 单独收尾运行中间产物，配合 --finalize-artifacts)")
    parser.add_argument("--include-terminal", action="store_true",
                        help="reset-failed 时连终止态失败(重复投递/上限类)一起清除，慎用")
    parser.add_argument("--include-skipped", action="store_true",
                        help="reset-failed 时把停机补记的 skipped（日目标达成时本轮未处理的"
                             "剩余岗位）也清回候选：从 results 归档并从 processed 移除")
    parser.add_argument("--index", type=int, default=0,
                        help="处理第几条 (read/decide时需要)")
    parser.add_argument("--indices", default="",
                        help="read：一次读多条，如 1,3,5；每条落盘 current_jd_<N>.json 并只打印摘要。"
                             "一次最多 5 条，超限直接拒绝并提示分批")
    parser.add_argument("--job-id", default="", dest="job_id",
                        help="write-decision：显式指定本条决策对应的岗位 id；不传则按 "
                             "队列第 N 条回填（岗位身份只认 jd_to_read.json 队列）")
    parser.add_argument("--extra", type=int, default=None,
                        help="init：今天临时加减投递目标。加份传正数（X 表示份数，示例数字不代表上限）；"
                             "临时降额传负数（-X 表示减掉的份数）；传 0 表示清除临时额度。"
                             "只影响当日，不改 user_profile.json")
    parser.add_argument("--finalize-artifacts", default='keep', dest='finalize_artifacts',
                        choices=list(ARTIFACT_FINALIZE_MODES),
                        help="运行中间产物收尾：keep=保留现状(默认，与旧行为一致)；"
                             "archive=归档到 _archive/run_<时间戳>/；"
                             "clean=直接删除 evidence/、current_jd_<N>.json、decisions/ 等"
                             "（decision_audit.jsonl、serial_progress.json、投递汇总.html 等永久数据不受影响）")
    parser.add_argument("--decision", default="",
                        help="AI决策 APPROVE/REJECT (write-decision时需要)")
    parser.add_argument("--reason", default="",
                        help="AI决策理由 (write-decision时可选)")
    parser.add_argument("--sub-json", default="", dest="sub_json",
                        help='四项子判定 JSON，如 {"location":{"verdict":"PASS","evidence":"..."},...}')
    parser.add_argument("--evidence-json", default="", dest="evidence_json",
                        help='证据映射 JSON，如 {"salary":"JD原文片段",...}')
    parser.add_argument("--sub-file", default="", dest="sub_file",
                        help='四项子判定 JSON 文件路径（Windows 下推荐，避免引号被吞）')
    parser.add_argument("--evidence-file", default="", dest="evidence_file",
                        help='证据映射 JSON 文件路径（Windows 下推荐）')
    parser.add_argument("--keyword", default="",
                        help="搜索关键词 (navigate-search/add-keyword时需要)")
    parser.add_argument("--city", default=_PROFILE_CITY,
                        help="城市编码 (默认从 user_profile.json 读取)")
    parser.add_argument("--ack-risk", action="store_true", dest="ack_risk",
                        help="人工确认风控页/限流已解除，清除停机标记（仅 --step init 生效）")
    parser.add_argument("--allow-incomplete", action="store_true", dest="allow_incomplete",
                        help="write-decision：允许写入结构不完整的决策票(仅特殊场景)")
    parser.add_argument("--tabs", action="store_true", dest="tabs",
                        help="doctor：输出 session 内所有 BOSS 标签页的 tabId/url/同页判定结果/卡片数")
    parser.add_argument("--force", action="store_true", dest="force",
                        help="evolve：跳过推荐页穷尽门禁强制换关键词（调试用，正常流程不要加）")
    args = parser.parse_args()


    globals()['ARTIFACT_MODE'] = (getattr(args, 'finalize_artifacts', 'keep') or 'keep')





    if args.step not in ('status', 'probe'):
        _lock, _holder = run_lock.acquire(args.step)
        if _lock is None:
            print("[锁] 另一轮任务正在进行: {0}".format(run_lock.describe(_holder)))
            print("     并行的两次投递会互相覆盖进度台账，本步骤已拒绝执行。")
            print("     确认那边的任务确实停了再重试；如果它是崩溃/强杀留下的残影，"
                  "直接重跑即可（持锁进程已退出会自动接管）。")
            print("     查看占用者: python scripts/run_lock.py --info")
            print("     确认无人在跑却一直提示占用: python scripts/run_lock.py --clear")
            sys.exit(2)

    try:


        if args.step not in ('finish', 'status', 'probe', 'finalize'):
            if args.step == 'init' and args.ack_risk:
                ack_stop('--ack-risk 人工确认')
            elif _halt_guard(f"--step {args.step}"):
                sys.exit(2)

        if args.step == 'init':

            if getattr(args, 'extra', None) is not None:
                try:
                    from scripts import profile_loader as _pl


                    _extra_in = int(args.extra)
                    _today_done = 0
                    if _extra_in > 0:
                        try:
                            from scripts import stats_core as _sc
                            _tj = (_sc.compute() or {}).get("today") or {}
                            _today_done = int(_tj.get("success_effective", _tj.get("success") or 0) or 0)
                        except Exception:
                            _today_done = 0
                        _need = _today_done + _extra_in - int(_pl.DAILY_TARGET)
                        if _need > _extra_in:




                            _extra_in = _need


                    _e = _pl.set_daily_extra(_extra_in, args.extra)
                    _eft = _pl.effective_daily_target()
                    if _e:
                        if _today_done:


                            print(f"[配额] 今天已投 {_today_done} 份（基础日目标 "
                                  f"{int(_pl.DAILY_TARGET)} 份），临时配额 {int(args.extra):+d} 份 → "
                                  f"生效目标 {_eft} 份（次日自动失效）")
                        else:
                            print(f"[配额] 今天临时配额 {_e:+d} 份，生效目标 {_eft} 份（次日自动失效）")
                    else:
                        print(f"[配额] 已清除临时配额，生效目标 {_eft} 份")
                except Exception as _e2:
                    print(f"[配额] ⚠ 临时配额设置失败: {_e2}")

            if not step_init(args.city):
                sys.exit(1)

        elif args.step == 'next-batch':
            step_next_batch()

        elif args.step == 'build-queue':
            step_build_queue(limit=args.index if args.index > 0 else 0)

        elif args.step == 'read':
            _raw_idxs = (getattr(args, 'indices', '') or '').strip()
            if _raw_idxs:
                _idxs = [s.strip() for s in _raw_idxs.replace('，', ',').split(',') if s.strip()]
                if not step_read_many(_idxs):
                    sys.exit(1)
            else:
                if args.index < 1:
                    print("ERROR: --index 必须 >= 1（或用 --indices 1,3,5 一次读多条）")
                    sys.exit(1)
                step_read(args.index)

        elif args.step == 'write-decision':
            if not args.decision:
                print("ERROR: 需要 --decision 参数 (APPROVE/REJECT)")
                sys.exit(1)
            if not step_write_decision(args.decision, args.reason,
                                       getattr(args, 'sub_json', ''), getattr(args, 'evidence_json', ''),
                                       getattr(args, 'sub_file', ''), getattr(args, 'evidence_file', ''),
                                       getattr(args, 'allow_incomplete', False),
                                       index=getattr(args, 'index', None),
                                       job_id=getattr(args, 'job_id', '')):


                sys.exit(1)

        elif args.step == 'decide':
            if args.index < 1:
                print("ERROR: --index 必须 >= 1")
                sys.exit(1)
            _decide_ok = step_decide(args.index)


            _fail_code = _decide_exit_code()
            if _fail_code:
                print(f"[串行] ✗ decide 未完成（{_DECIDE_FAILURE.get('kind') or 'unknown'}），退出码 {_fail_code}")
                sys.exit(_fail_code)

            _ = _decide_ok

        elif args.step == 'evolve':
            step_evolve(args.city, force=getattr(args, 'force', False))

        elif args.step == 'navigate-search':
            if not args.keyword:
                print("ERROR: 需要 --keyword 参数")
                sys.exit(1)
            step_navigate_search(args.keyword, args.city, force=getattr(args, 'force', False))

        elif args.step == 'add-keyword':
            if not args.keyword:
                print("ERROR: 需要 --keyword 参数")
                sys.exit(1)
            step_add_keyword(args.keyword)

        elif args.step == 'reset-failed':
            step_reset_failed(include_terminal=getattr(args, 'include_terminal', False),
                              include_skipped=getattr(args, 'include_skipped', False))

        elif args.step == 'doctor':

            if not step_doctor(tabs=getattr(args, 'tabs', False)):
                sys.exit(1)

        elif args.step == 'finish':
            step_finish()

        elif args.step == 'orphan-scan':
            if not step_orphan_scan():
                sys.exit(1)

        elif args.step == 'rebind':
            if not step_rebind(getattr(args, 'job_id', ''), index=getattr(args, 'index', 0) or 0):
                sys.exit(1)

        elif args.step == 'probe':
            if not step_probe():
                sys.exit(1)

        elif args.step == 'status':
            step_status()

        elif args.step == 'finalize':
            _fo = _finalize_run_artifacts(args.finalize_artifacts)
            if _fo.get('failed'):
                sys.exit(1)
    finally:



        try:
            _lk = locals().get('_lock')
            if _lk is not None:
                _lk.release()
        except Exception as _rl_e:
            print('[锁] 释放失败: {0}'.format(_rl_e))


if __name__ == "__main__":
    main()