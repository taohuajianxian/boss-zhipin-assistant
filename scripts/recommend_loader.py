#!/usr/bin/env python3



































import json
try:
    from scripts.atomic_io import atomic_dump_json
except ImportError:
    from atomic_io import atomic_dump_json

import time
import random
import sys
import os

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SKILL_DIR)

from scripts.profile_loader import WORK_DIR, CITY_CODE as _PROFILE_CITY

from scripts.webbridge_client import (
    SESSION, navigate, evaluate, scroll_page,
    ensure_active_tab, ensure_active_tab_ex, set_target_tab, get_target_tab,
    health_check, extract_jobs, parse_salary_max,


    JOB_CARD_SELECTOR, extract_jobs_detail, get_target_tab_id,
    navigate_tab, settle_single_boss_tab,

    job_card_count,
)
from scripts.surface_cache import KEEP_FIELDS, append_cache





RECOMMEND_URL = "https://www.zhipin.com/web/geek/jobs?ka=header-jobs"


BATCH_SIZE = 50
MAX_SCROLLS_PER_BATCH = 8
RENDER_WAIT = 3




MAX_TOTAL_SCROLLS = 450
SCROLL_BUDGET_STEP = 50
SCROLL_BUDGET_MAX_EXTRA = 150
STABLE_THRESHOLD = 4


RECOMMEND_POOL_TARGET = 450


def _pool_target():

    try:
        return int((_state or {}).get("pool_target") or RECOMMEND_POOL_TARGET)
    except (TypeError, ValueError):
        return RECOMMEND_POOL_TARGET


def _scroll_cap():

    try:
        _extra = int((_state or {}).get("scroll_budget_extra") or 0)
    except (TypeError, ValueError):
        _extra = 0
    _extra = max(0, min(_extra, SCROLL_BUDGET_MAX_EXTRA))
    return MAX_TOTAL_SCROLLS + _extra




BATCH_STATE_FILE = os.path.join(WORK_DIR, "batch_state.json")





_state = {
    "total_cards": 0,
    "total_extracted": 0,
    "total_scrolls": 0,
    "scroll_budget_extra": 0,
    "exhausted": False,
    "exhaust_reason": "",
    "batch_num": 0,
    "page_num": 1,
    "page_base": 0,
    "pool_target": RECOMMEND_POOL_TARGET,
}


def _load_state():








    global _state
    if os.path.exists(BATCH_STATE_FILE):
        try:
            with open(BATCH_STATE_FILE, 'r', encoding='utf-8-sig') as f:
                saved = json.load(f)
                _state.update(saved)
        except (json.JSONDecodeError, IOError) as e:
            print(f"[状态] 加载 batch_state.json 失败: {e}，使用默认状态")
    return _state


def _save_state():




    try:
        atomic_dump_json(BATCH_STATE_FILE, _state, indent=2)
    except IOError as e:
        print(f"[状态] 保存 batch_state.json 失败: {e}")


def navigate_to_recommend(city_code=_PROFILE_CITY):








    url = RECOMMEND_URL





    ok, tab_id, land, detail = settle_single_boss_tab(
        prefer_tab_id=get_target_tab_id(), prefer_url=url,
        require_cards=True, ready_timeout=30.0, expect_query=False,
        timeout_wait=12)
    if not ok:
        print(f"[导航] ERROR: 无法建立 BOSS 推荐页 ({detail})")
        return False
    print(f"[导航] {url} → tab={tab_id} {land[:90]}")

    card_count = _count_unique_cards()
    if card_count == 0:
        print("[警告] 推荐页无岗位卡片（提取为空或失败），可能页面未渲染完成")
        time.sleep(3)
        card_count = _count_unique_cards()
    _state["total_cards"] = card_count
    _save_state()
    return card_count > 0


def _count_cards():








    try:
        return int(job_card_count())
    except Exception:
        return 0


def _count_unique_cards():

    try:
        from scripts.webbridge_client import extract_jobs as _ej
        _jobs = _ej() or []
        if _jobs:
            return len(_jobs)
    except Exception:
        pass
    return 0


def _force_load_pool(max_rounds=8):

    gained = 0
    for i in range(max_rounds):
        if _state["total_scrolls"] >= _scroll_cap():
            print(f"[分批] 强化加载中止：已达滚动上限 {_scroll_cap()} 次")
            break
        scroll_page()
        _state["total_scrolls"] += 1
        time.sleep(2.0)
        cur = _count_unique_cards()
        delta = cur - _state["total_cards"]
        if delta > 0:
            print(f"[分批] 强化加载第{i + 1}轮: 卡片{cur} (新增{delta})，继续逼近池容量")
            _state["total_cards"] = cur
            gained += delta
            if cur >= _pool_target():
                break
        else:
            print(f"[分批] 强化加载第{i + 1}轮: 卡片{cur} (无新增)")
    _save_state()
    return gained


def _card_diag():





    try:
        d = extract_jobs_detail()
        return int(d.get("total") or 0), int(d.get("parsed") or 0), int(d.get("failed") or 0)
    except Exception as e:
        print(f"[分批] ⚠ 解析诊断失败: {e}")
        return 0, 0, 0


def _check_end_marker():

    result = evaluate("""
    (function(){
        var bodyText = document.body.innerText || '';
        var markers = [
            '没有更多了', '已经到底', '没有更多', '到底了',
            '已加载全部', '暂无更多', 'No more'
        ];
        for (var i = 0; i < markers.length; i++) {
            if (bodyText.indexOf(markers[i]) >= 0) return 'true';
        }
        return 'false';
    })()
    """) or "false"
    return result == "true"


def probe_pager():









    js = r"""
    (function(){
      var out = {has_pager: false, cur: null, total: null, has_next: false, next_text: null};
      var box = document.querySelector('.options-pages')
             || document.querySelector('[class*="options-pages"]')
             || document.querySelector('.pagination')
             || document.querySelector('[class*="pagination"]')
             || document.querySelector('[class*="page-area"]');
      var next = null;
      var nodes = document.querySelectorAll('a,button,span,div');
      for (var i = 0; i < nodes.length; i++) {
        var t = (nodes[i].innerText || '').trim();
        if (t === '下一页') { next = nodes[i]; break; }
      }
      if (!next) next = document.querySelector('a[ka*="page-next"], a[ka="next"]');
      if (!box && !next) return JSON.stringify(out);
      out.has_pager = true;
      var nums = [];
      var scope = box || document;
      var items = scope.querySelectorAll('a,span,li');
      for (var j = 0; j < items.length; j++) {
        var tt = (items[j].innerText || '').trim();
        if (/^\d+$/.test(tt)) nums.push(parseInt(tt, 10));
      }
      if (nums.length) {
        nums.sort(function(a, b){ return a - b; });
        out.total = nums[nums.length - 1];
      }
      var sel = box ? box.querySelector('.selected, .cur, .active') : null;
      if (sel && /^\d+$/.test((sel.innerText || '').trim())) {
        out.cur = parseInt((sel.innerText || '').trim(), 10);
      } else if (out.total) {
        out.cur = 1;
      }
      if (next) {
        var cls = String(next.className || '');
        var dis = cls.indexOf('disabled') >= 0 || cls.indexOf('forbid') >= 0
                  || next.getAttribute('disabled') !== null
                  || String(next.getAttribute('aria-disabled') || '') === 'true';
        out.has_next = !dis;
        out.next_text = (next.innerText || '').trim();
      }
      return JSON.stringify(out);
    })()
    """
    try:
        raw = evaluate(js) or "{}"
        data = json.loads(raw) if isinstance(raw, str) else (raw or {})
    except Exception as e:
        print(f"[分批] 分页探测失败({e})，按无分页器处理")
        return {"has_pager": False, "cur": None, "total": None, "has_next": False}
    return data


def goto_next_page():

    js = r"""
    (function(){
      var nodes = document.querySelectorAll('a,button,span,div');
      for (var i = 0; i < nodes.length; i++) {
        var t = (nodes[i].innerText || '').trim();
        if (t === '下一页') { nodes[i].click(); return 'clicked'; }
      }
      var k = document.querySelector('a[ka*="page-next"], a[ka="next"]');
      if (k) { k.click(); return 'clicked'; }
      return 'not_found';
    })()
    """
    try:
        res = evaluate(js)
    except Exception as e:
        print(f"[分批] 翻页点击失败({e})")
        return False
    if str(res).strip() != "clicked":
        print("[分批] 翻页失败: 未找到可点击的下一页")
        return False
    time.sleep(2.5)
    for _ in range(6):
        if _count_cards() > 0:
            break
        time.sleep(1.0)
    print("[分批] ★ 已翻到下一页, 页内滚动计数已重置")
    return True


def _try_paging(stable_note):




    info = probe_pager()
    if not info.get("has_pager"):
        print(f"[分批] 覆盖诊断: 本页无分页器(单页{_state.get('total_cards', 0)}条), "
              f"滚动{stable_note}即为该关键词的全部可投岗位")
        return False
    print(f"[分批] 检测到分页器: 第{info.get('cur') or '?'}/{info.get('total') or '?'}页, "
          f"下一页可用={info.get('has_next')}")
    if not info.get("has_next"):
        print("[分批] 分页器已无下一页")
        return False
    if not goto_next_page():
        return False
    _state["page_num"] = int(_state.get("page_num", 1) or 1) + 1
    _state["page_base"] = int(_state.get("total_extracted", 0) or 0)
    _state["total_cards"] = 0
    _save_state()
    print(f"[分批] 已进入第{_state['page_num']}页, 累计已提取{_state['total_extracted']}条")
    return True


def _extract_new_jobs(from_index, order_base=0):









    jobs = extract_jobs()


    seen = set()
    unique_jobs = []
    for job in jobs:
        jid = job.get('jobId', '')
        if jid and jid not in seen:
            seen.add(jid)
            unique_jobs.append(job)


    for job in unique_jobs:
        salary_str = job.get('salary', '')
        job['salary_max_k'] = parse_salary_max(salary_str)

    _state["total_cards"] = len(unique_jobs)


    if len(unique_jobs) <= from_index:
        return []

    new_jobs = unique_jobs[from_index:]
    for i, job in enumerate(new_jobs):
        job['page_order'] = order_base + from_index + i


    slim_jobs = []
    for job in new_jobs:
        slim = {k: job.get(k, '') for k in KEEP_FIELDS}
        slim_jobs.append(slim)

    return slim_jobs


def scroll_next_batch(cache_file="surface_cache.json"):



























    _load_state()

    if _state["exhausted"] and int(_state["total_cards"] or 0) < _pool_target():
        print(f"[分批] ⚠ 旧状态标记为已穷尽，但池容量仅 {_state['total_cards']}/{_pool_target()}: "
              f"原因为「{_state['exhaust_reason']}」。按池容量指标撤销穷尽标记，继续加载")
        _state["exhausted"] = False
        _state["exhaust_reason"] = ""
        _save_state()

    if _state["exhausted"]:
        print(f"[分批] 已穷尽({_state['exhaust_reason']})，不再滚动")
        print(f"[分批] 累计提取 {_state['total_extracted']} 条，总滚动 {_state['total_scrolls']} 次")
        return {
            "batch_num": _state["batch_num"],
            "new_jobs": [],
            "new_count": 0,
            "total_extracted": _state["total_extracted"],
            "total_cards": _state["total_cards"],
            "exhausted": True,
            "exhaust_reason": _state["exhaust_reason"],
        }

    _state["batch_num"] += 1
    batch_num = _state["batch_num"]

    _page_base = int(_state.get("page_base", 0) or 0)
    from_index = _state["total_extracted"] - _page_base
    print(f"\n[分批] === 第{batch_num}批 === 从 page_order={_page_base + from_index} 开始"
          f"（第{_state.get('page_num', 1)}页, 页内偏移{from_index}）")
    print(f"[分批] 目标: 新增 {BATCH_SIZE} 条 (最多滚动 {MAX_SCROLLS_PER_BATCH} 次)")
    print(f"[分批] 累计进度: 已提取{_state['total_extracted']}条, 已滚动{_state['total_scrolls']}次"
          f"/{_scroll_cap()}次上限(还可滑{max(0, _scroll_cap() - _state['total_scrolls'])}次)")

    stable_count = 0
    batch_scrolls = 0

    while batch_scrolls < MAX_SCROLLS_PER_BATCH:

        if _state["total_scrolls"] >= _scroll_cap():
            _cur = int(_state["total_cards"] or 0)
            if _cur < _pool_target():
                _cap = _scroll_cap()
                if _cap < MAX_TOTAL_SCROLLS + SCROLL_BUDGET_MAX_EXTRA:

                    _state["scroll_budget_extra"] = int(_state.get("scroll_budget_extra") or 0) + SCROLL_BUDGET_STEP
                    _new_cap = _scroll_cap()
                    print(f"[分批] 滚动预算用尽({_cap}次)但池仅 {_cur}/{_pool_target()}："
                          f"自动续期 +{SCROLL_BUDGET_STEP} → 新上限 {_new_cap} 次，继续加载")
                    _save_state()
                else:
                    print(f"[分批] ⛔ 滚动预算用尽且续期到顶({_cap}次)，池容量 {_cur}/{_pool_target()}，"
                          f"不判穷尽、不允许换关键词")
                    print("[分批] ★ 恢复路径（脚本不自行刷新页面）:")
                    print("[分批]   1) 确认推荐页已登录、渲染正常，人工把页面滚回顶部")
                    print("[分批]   2) --step next-batch 继续加载")
                    print(f"[分批]   3) 若确认池子确实到底，直接 --step build-queue 用现有 {_cur} 条建队继续投")
                    _save_state()
                    return {
                        "batch_num": batch_num,
                        "new_jobs": [],
                        "new_count": 0,
                        "total_extracted": _state["total_extracted"],
                        "total_cards": _cur,
                        "exhausted": False,
                        "exhaust_reason": "",
                        "error": f"scroll_budget_exhausted: {_cur}/{_pool_target()} (cap={_cap})",
                    }
            if _state["total_scrolls"] >= _scroll_cap():
                _state["exhausted"] = True
                _state["exhaust_reason"] = f"达到全局滚动上限{_scroll_cap()}次"
                print(f"[分批] {_state['exhaust_reason']}")
                _save_state()
                break


        if _check_end_marker():
            if _try_paging("检测到底部标记"):
                stable_count = 0
                batch_scrolls = 0
                from_index = _state["total_extracted"] - _page_base
                continue
            _cur_marker = _count_unique_cards()
            if _cur_marker > _state["total_cards"]:
                _state["total_cards"] = _cur_marker
            if int(_state["total_cards"] or 0) < _pool_target():
                print(f"[分批] ⛔ 出现底部标记，但池容量仅 {_state['total_cards']}/{_pool_target()}，"
                      f"不判穷尽、不换关键词；执行强化加载")
                _gain = _force_load_pool()
                if _gain > 0:
                    stable_count = 0
                    batch_scrolls = 0
                    from_index = _state["total_extracted"] - _page_base
                    continue
                _save_state()
                return {
                    "batch_num": batch_num,
                    "new_jobs": [],
                    "new_count": 0,
                    "total_extracted": _state["total_extracted"],
                    "total_cards": _state["total_cards"],
                    "exhausted": False,
                    "exhaust_reason": "",
                    "error": f"pool_incomplete: {_state['total_cards']}/{_pool_target()}",
                }
            _state["exhausted"] = True
            _state["exhaust_reason"] = f"检测到底部标记且已达池容量{_pool_target()}"
            print(f"[分批] {_state['exhaust_reason']}")
            _save_state()
            break


        scroll_page()
        _state["total_scrolls"] += 1
        batch_scrolls += 1
        time.sleep(random.uniform(0.8, 1.5))


        if batch_scrolls % 2 == 0:
            time.sleep(RENDER_WAIT)
            current_cards = _count_unique_cards()
            new_since_scroll = current_cards - _state["total_cards"]

            if new_since_scroll > 0:
                print(f"[分批] 滚动{_state['total_scrolls']}: 卡片{current_cards} (本批新增{new_since_scroll})")
                _state["total_cards"] = current_cards
                stable_count = 0
            else:
                stable_count += 1
                print(f"[分批] 滚动{_state['total_scrolls']}: 卡片{current_cards} (无新增, 稳定{stable_count}/{STABLE_THRESHOLD})")


            if stable_count >= STABLE_THRESHOLD:
                if _try_paging(f"连续{STABLE_THRESHOLD}次无新增"):
                    stable_count = 0
                    batch_scrolls = 0
                    page_base = int(_state.get("page_base", 0) or 0)
                    from_index = _state["total_extracted"] - page_base
                    if page_base != _page_base:
                        _page_base = page_base
                    continue



                if int(current_cards or 0) <= 0:
                    print("[分批] ⛔ 页面上没有任何岗位卡片，疑似未加载完成或掉登录；"
                          "本次不判穷尽，也不改关键词。请先确认页面已正常打开后重试")
                    _save_state()
                    return {
                        "batch_num": batch_num,
                        "new_jobs": [],
                        "new_count": 0,
                        "total_extracted": _state["total_extracted"],
                        "total_cards": 0,
                        "exhausted": False,
                        "exhaust_reason": "",
                        "error": "no_cards",
                    }



                _t, _p, _f = _card_diag()
                if _f > 0:
                    print(f"[分批] ⛔ 卡片{_t}张、解析成功{_p}条、解析失败{_f}条，"
                          f"疑似页面结构变化；本次不判穷尽，也不改关键词")
                    _save_state()
                    return {
                        "batch_num": batch_num,
                        "new_jobs": [],
                        "new_count": 0,
                        "total_extracted": _state["total_extracted"],
                        "total_cards": _t,
                        "exhausted": False,
                        "exhaust_reason": "",
                        "error": f"parse_failed: 失败{_f}/{_t}",
                    }
                _target = _pool_target()
                if int(current_cards or 0) < _target:
                    print(f"[分批] ⛔ 池容量未达标: 当前 {int(current_cards or 0)}/{_target} 张。"
                          f"连续无新增不等于穷尽，不判穷尽、不允许换关键词，执行强化加载")
                    _gain = _force_load_pool()
                    if _gain > 0:
                        print(f"[分批] 强化加载新增 {_gain} 张，继续滚动逼近 {_target}")
                        stable_count = 0
                        batch_scrolls = 0
                        continue
                    print(f"[分批] ⛔ 强化加载后仍停在 {_state['total_cards']}/{_target}，"
                          f"本次不判穷尽、不换关键词；请人工确认推荐页是否正常（掉登录/风控）")
                    _save_state()
                    return {
                        "batch_num": batch_num,
                        "new_jobs": [],
                        "new_count": 0,
                        "total_extracted": _state["total_extracted"],
                        "total_cards": _state["total_cards"],
                        "exhausted": False,
                        "exhaust_reason": "",
                        "error": f"pool_incomplete: {_state['total_cards']}/{_target}",
                    }
                _state["exhausted"] = True
                _state["exhaust_reason"] = f"连续{STABLE_THRESHOLD}次无新增且已达池容量{_target}"
                print(f"[分批] {_state['exhaust_reason']}")
                _save_state()
                break


            new_total = current_cards - from_index
            if new_total >= BATCH_SIZE:
                print(f"[分批] 本批已新增{new_total}条，达到目标{BATCH_SIZE}，停止滚动")
                break


    new_jobs = _extract_new_jobs(from_index, order_base=_page_base)

    if new_jobs:

        append_cache(new_jobs, cache_file)
        _state["total_extracted"] += len(new_jobs)
        print(f"[分批] 第{batch_num}批提取 {len(new_jobs)} 条，累计 {_state['total_extracted']} 条")


        for i, j in enumerate(new_jobs[:5]):
            print(f"  [{j.get('page_order','?')}] {j.get('title','')[:25]} | {j.get('salary','')} | {j.get('company','')[:15]}")
        if len(new_jobs) > 5:
            print(f"  ... 共{len(new_jobs)}条")
    else:
        print(f"[分批] 第{batch_num}批无新岗位")
        if not _state["exhausted"]:
            if int(_state["total_cards"] or 0) < _pool_target():
                print(f"[分批] ⛔ 本批无新岗位，但池容量仅 {_state['total_cards']}/{_pool_target()}，"
                      f"不判穷尽、不换关键词；请重跑 --step next-batch 继续加载")
            else:
                _state["exhausted"] = True
                _state["exhaust_reason"] = f"本批无新岗位且已达池容量{_pool_target()}"


    _save_state()


    if not _state["exhausted"]:
        print(f"\n[分批] ★ 本批处理完后，必须继续运行 --step next-batch 加载第{batch_num + 1}批")
        print(f"[分批] ★ 当前页面还有更多岗位可向下滚动，不要停在第一批！")
    else:
        print(f"\n[分批] ★ 已穷尽: {_state['exhaust_reason']}")
        print(f"[分批] ★ 总计 {_state['total_extracted']} 条岗位，{_state['total_scrolls']} 次滚动")

    return {
        "batch_num": batch_num,
        "new_jobs": new_jobs,
        "new_count": len(new_jobs),
        "total_extracted": _state["total_extracted"],
        "total_cards": _state["total_cards"],
        "exhausted": _state["exhausted"],
        "exhaust_reason": _state["exhaust_reason"],
    }


def is_exhausted():

    _load_state()
    return _state["exhausted"]


def get_state():

    _load_state()
    return dict(_state)


def clear_exhausted(reason=""):




    _load_state()
    if not _state.get("exhausted"):
        return False
    _old = _state.get("exhaust_reason") or ""
    _state["exhausted"] = False
    _state["exhaust_reason"] = ""
    _state["exhaust_cleared_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    _state["exhaust_cleared_note"] = f"现场探测撤销旧标记: {reason or '-'}（原: {_old or '-'}）"
    _save_state()
    return True


def reset_state():

    _state.update({
        "total_cards": 0,
        "total_extracted": 0,
        "total_scrolls": 0,
        "scroll_budget_extra": 0,
        "exhausted": False,
        "exhaust_reason": "",
        "batch_num": 0,

        "page_num": 1,
        "page_base": 0,
    })
    _save_state()
    print("[状态] 已重置分批进度 (batch_state.json 已清零)")






def exhaust_lazy_load(max_scrolls=MAX_TOTAL_SCROLLS, stable_threshold=STABLE_THRESHOLD,
                      progress_callback=None):




    print("[穷尽] exhaust_lazy_load 已废弃，建议使用 scroll_next_batch() 分批模式")
    print("-" * 50)

    while not _state["exhausted"] and _state["total_scrolls"] < max_scrolls:
        result = scroll_next_batch()
        if progress_callback:
            progress_callback(_state["total_scrolls"], result["total_cards"], result["new_count"])

    return {
        "total_cards": _state["total_cards"],
        "total_scrolls": _state["total_scrolls"],
        "exhausted": _state["exhausted"],
        "reason": _state["exhaust_reason"],
    }


def main():





    global BATCH_SIZE
    import argparse
    parser = argparse.ArgumentParser(description="推荐页导航 + 分批懒加载")
    parser.add_argument("--city", default=_PROFILE_CITY, help="城市编码 (从user_profile读取)")
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE, help="每批目标岗位数")
    parser.add_argument("--reset", action="store_true", help="重置分批状态（新一轮开始时用）")
    args = parser.parse_args()

    BATCH_SIZE = args.batch_size

    if args.reset:
        reset_state()
        print("[CLI] 已重置状态，准备从头开始")

    if not health_check():
        print("WebBridge 不可达，请先运行 env_check.py")
        sys.exit(1)

    if not ensure_active_tab():
        print("无法建立标签页")
        sys.exit(1)


    if not navigate_to_recommend(args.city):
        print("导航到推荐页失败")
        sys.exit(1)


    print(f"\n[CLI测试] 开始分批加载 (每批 {BATCH_SIZE} 条)")
    print("=" * 60)

    while not is_exhausted():
        result = scroll_next_batch()
        print(f"\n[批次{result['batch_num']}] 新增{result['new_count']}条, 累计{result['total_extracted']}条, 穷尽={result['exhausted']}")


    print("\n" + "=" * 60)
    print(f"分批加载完成:")
    print(f"  总批次: {_state['batch_num']}")
    print(f"  总卡片数: {_state['total_cards']}")
    print(f"  总提取数: {_state['total_extracted']}")
    print(f"  总滚动次数: {_state['total_scrolls']}")
    print(f"  是否穷尽: {_state['exhausted']}")
    print(f"  穷尽原因: {_state['exhaust_reason']}")
    print("=" * 60)


def _cli_entry():







    _root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if _root not in sys.path:
        sys.path.insert(0, _root)
    from scripts import run_lock as _rl
    lock, holder = _rl.acquire("recommend", note="CLI 独立运行")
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