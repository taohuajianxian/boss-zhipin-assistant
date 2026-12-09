








import json
import os
import re
import time

CHAT_URL = 'https://www.zhipin.com/web/geek/chat'


_LIST_JS = """
(function(){
    var items = document.querySelectorAll('.user-list li');
    var rows = [];
    for (var i = 0; i < items.length && i < 60; i++) {
        var raw = items[i].innerText || '';
        var parts = raw.split('\\n');
        var lines = [];
        for (var j = 0; j < parts.length; j++) {
            var t = (parts[j] || '').replace(/\\s+/g, ' ').trim();
            if (t) { lines.push(t); }
        }
        if (lines.length) { rows.push(lines); }
    }
    return JSON.stringify(rows);
})()
"""

_AREA_PREFIX = ('杭州', '浙江', '上海', '北京', '深圳', '广州', '宁波', '南京', '苏州')

_GENERIC_NAMES = frozenset((
    '文化', '科技', '集团', '酒店', '传媒', '实业', '贸易', '网络', '信息', '智能',
    '服务', '管理', '策划', '运营', '旅游', '民宿', '公寓', '娱乐', '餐饮', '影业',
    '教育', '医疗', '商业', '发展', '投资', '控股', '股份', '电子', '商务', '咨询',
    '工作室', '有限', '公司', '中心', '平台', '有限公司', '有限责任公司', '分公司',
    '股份有限公司', '集团有限', '科技有限', '文化传媒', '酒店管理', '网络科技',
))

_ANONYMOUS_HINTS = ('某', '保密', '匿名', '不便透露')

_TITLE_NOISE = (
    '高级', '资深', '急招', '急聘', '诚聘', '招聘', '双休', '五险一金', '包吃住',
    '兼职', '全职', '实习', '接受小白', '可小白', '高薪', '周末双休', '长期合作',
)

_TITLE_CORE = (
    '品牌策划', '活动策划', '内容运营', '创意策划', '营销策划', '宣传策划',
    '策划执行', '短剧', '新媒体运营', '会展', '展陈', '运营总监', '运营主管',
    '活动运营', '内容策划', '品牌运营', '项目运营', '运营专员', '运营经理',
)


def is_anonymous_company(company):





    raw = _norm(company)
    if not raw:
        return False
    for hint in _ANONYMOUS_HINTS:
        if hint in raw:
            return True
    return False


def title_keys(title):

    raw = str(title or '')
    for noise in _TITLE_NOISE:
        raw = raw.replace(noise, ' ')
    raw = re.sub(u'[\\s\u3000（）()\\[\\]【】·、,，/|]+', ' ', raw)
    out = []
    for seg in raw.split(' '):
        seg = seg.strip()
        if len(seg) < 2:
            continue
        for core in _TITLE_CORE:
            if core in seg and core not in out:
                out.append(core)
    for core in _TITLE_CORE:
        if core in raw and core not in out:
            out.append(core)
    return out[:4]


def _norm(text):

    s = str(text or '')
    s = re.sub(u'[\u2026]', '', s)
    s = re.sub(r'\.{2,}', '', s)
    s = re.sub(u'[\\s\u3000（）()\\[\\]【】·、,，]', '', s)
    return s


def company_keys(company):





    raw = _norm(company)
    keys = []
    if len(raw) >= 5 and raw[:2] in _AREA_PREFIX:
        rest = raw[2:]
        if len(rest) >= 3:
            keys.append(rest[:4])
            if len(rest) >= 6:
                keys.append(rest[:6])
    if len(raw) >= 4:
        keys.append(raw[:4])
    if len(raw) >= 6:
        keys.append(raw[:6])
    if 2 <= len(raw) <= 3 and raw not in _GENERIC_NAMES:
        keys.append(raw)
    out = []
    for k in keys:
        if len(k) >= 2 and k not in out and k not in _GENERIC_NAMES:
            out.append(k)
    return out


def parse_rows(raw):

    rows = []
    data = raw
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except Exception:
            data = []
    if not isinstance(data, list):
        return rows
    for lines in data:
        if not isinstance(lines, list) or not lines:
            continue
        who = ''
        chat_time = ''
        delivered = False
        for line in lines:
            if not chat_time and re.match(r'^(\d{1,2}:\d{2}|昨天|星期[一二三四五六日]|\d{1,2}月\d{1,2}日)$', line):
                chat_time = line
                continue
            if '[送达]' in line or '送达' in line:
                delivered = True
            if not who and not re.match(r'^\[.*\]$', line):
                who = line
        body = lines[-1] if len(lines) > 1 else ''
        rows.append({
            'chat_time': chat_time,
            'who': who,
            'delivered': delivered,
            'body': body,
            'raw': ' | '.join(lines),
        })
    return rows


def _load_json(path, default):
    try:
        with open(path, encoding='utf-8-sig') as f:
            return json.load(f)
    except Exception:
        return default


def load_recent_success(work_dir, limit=20):









    progress = _load_json(os.path.join(work_dir, 'serial_progress.json'), {})
    serial_results = progress.get('results') or []
    serial_by_job = {}
    for r in serial_results:
        if isinstance(r, dict) and r.get('jobId'):
            serial_by_job[r['jobId']] = r

    succ = []
    seen = set()
    unified = _load_json(os.path.join(work_dir, 'delivery_unified.json'), {})
    rows = unified.get('delivered') if isinstance(unified, dict) else None
    for r in (rows or []):
        if not isinstance(r, dict):
            continue
        jid = r.get('jobId')
        if not jid or jid in seen:
            continue
        if (r.get('status') or 'success') != 'success':
            continue
        seen.add(jid)
        aux = serial_by_job.get(jid) or {}
        succ.append({
            'jobId': jid,
            'title': r.get('title') or aux.get('title') or '',
            'company': r.get('company') or aux.get('company') or '',
            'deliver_status': 'success',
            'deliver_detail': r.get('detail') or aux.get('deliver_detail') or '',
            'chat_verified': bool(r.get('chat_verified')),
        })


    if not succ:
        for r in serial_results:
            if not isinstance(r, dict) or r.get('deliver_status') != 'success':
                continue
            jid = r.get('jobId')
            if not jid or jid in seen:
                continue
            seen.add(jid)
            succ.append({
                'jobId': jid,
                'title': r.get('title') or '',
                'company': r.get('company') or '',
                'deliver_status': 'success',
                'deliver_detail': r.get('deliver_detail') or '',
                'chat_verified': bool(r.get('chat_verified')),
            })

    if limit and limit > 0:
        succ = succ[-int(limit):]

    succ.sort(key=lambda x: 1 if x.get('chat_verified') else 0)
    return succ


def load_companies(work_dir):

    path = os.path.join(work_dir, 'decision_audit.jsonl')
    companies = {}
    times = {}
    try:
        with open(path, encoding='utf-8-sig') as f:
            for line in f:
                line = (line or '').strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                jid = rec.get('jobId')
                if not jid:
                    continue
                comp = rec.get('job_company') or ''
                if comp:
                    companies[jid] = comp
                ts = rec.get('ts') or ''
                if ts:
                    times[jid] = ts
    except Exception:
        pass
    return companies, times


def load_delivered_companies(work_dir):






    out = {}

    def _absorb(items, key_company='company', key_status=''):
        for rec in items or []:
            if not isinstance(rec, dict):
                continue
            jid = rec.get('jobId')
            if not jid:
                continue
            if key_status and rec.get(key_status) not in ('success', None):
                continue
            comp = rec.get(key_company) or ''
            if comp and jid not in out:
                out[jid] = comp

    data = _load_json(os.path.join(work_dir, 'delivery_unified.json'), {})
    if isinstance(data, dict):
        _absorb(data.get('delivered'), key_status='status')
    data = _load_json(os.path.join(work_dir, 'stream_progress.json'), {})
    if isinstance(data, dict):
        _absorb(data.get('delivered'))
    data = _load_json(os.path.join(work_dir, 'surface_cache.json'), [])
    if isinstance(data, list):
        _absorb(data)
    return out


def match_entries(entries, rows):






    results = []
    for ent in entries:
        company = ent.get('company')
        keys = company_keys(company)
        anon = is_anonymous_company(company)
        hit = None
        matched_by = ''
        if keys:
            for row in rows:
                who = _norm(row.get('who'))
                if not who:
                    continue
                for k in keys:
                    if k and k in who:
                        hit = row
                        matched_by = 'company'
                        break
                if hit:
                    break
        if hit is None and (anon or not keys):
            tkeys = title_keys(ent.get('title'))
            if tkeys:
                for row in rows:
                    raw = _norm(row.get('raw'))
                    if not raw:
                        continue
                    for k in tkeys:
                        if k and k in raw:
                            hit = row
                            matched_by = 'title'
                            break
                    if hit:
                        break
        item = {
            'jobId': ent.get('jobId'),
            'title': ent.get('title'),
            'company': company,
            'deliver_ts': ent.get('ts'),
            'matched': bool(hit),
            'anonymous': anon,
        }
        if hit:
            item['matched_by'] = matched_by
            item['chat_time'] = hit.get('chat_time')
            item['chat_who'] = hit.get('who')
            item['delivered'] = hit.get('delivered')


            _ok = bool(hit.get('delivered'))
            item['evidence'] = 'strong' if _ok else 'weak'
            item['state'] = 'verified' if _ok else 'weak'
            results.append(item)
            continue
        item['matched_by'] = ''
        item['evidence'] = 'none'
        item['state'] = 'unverified' if anon else 'missing'
        if anon:
            item['reason'] = '公司名为平台脱敏占位，且职位关键词未在会话列表命中'
        elif not keys:
            if _norm(company):
                item['reason'] = '公司名过短或为通用词，无法比对'
            else:
                item['reason'] = '公司名缺失，无法比对'
        else:
            item['reason'] = '消息列表未找到该公司会话'
        results.append(item)
    return results


def write_back_verified(work_dir, items):




















    path = os.path.join(work_dir, 'delivery_unified.json')
    data = _load_json(path, {})
    changed = 0
    missing_marked = 0
    if not isinstance(data, dict):
        return {'verified': 0, 'changed': 0, 'missing': 0, 'weak': 0}


    conv = {}
    for it in items or []:
        jid = it.get('jobId')
        if not jid:
            continue
        _st = it.get('state')



        if _st == 'unverified':
            continue
        if _st in ('verified', 'weak', 'missing'):
            conv[str(jid)] = _st
            continue
        if it.get('matched'):
            conv[str(jid)] = 'verified' if it.get('delivered', True) else 'weak'
        elif not it.get('anonymous'):
            conv[str(jid)] = 'missing'
    if not conv:
        return {'verified': 0, 'changed': 0, 'missing': 0, 'weak': 0}

    stamp = time.strftime('%Y-%m-%d %H:%M:%S')
    rank = {'unverified': 0, 'missing': 1, 'weak': 2, 'verified': 3}
    for rec in data.get('delivered') or []:
        if not isinstance(rec, dict):
            continue
        jid = str(rec.get('jobId') or '')
        new_state = conv.get(jid)
        if not new_state:
            continue
        old_state = rec.get('chat_state')
        if old_state not in rank:

            if rec.get('chat_verified') is True or rec.get('chat_evidence') == 'strong':
                old_state = 'verified'
            elif rec.get('chat_evidence') == 'weak':
                old_state = 'weak'
            elif rec.get('chat_verified') is False:
                old_state = 'missing'
            else:
                old_state = 'unverified'
        if rank[new_state] < rank.get(old_state, 0):
            continue
        dirty = False


        if new_state != 'missing' and rec.get('chat_state') != new_state:
            rec['chat_state'] = new_state
            rec['chat_state_at'] = stamp
            dirty = True
        if new_state == 'verified':
            if rec.get('chat_verified') is not True:
                rec['chat_verified'] = True
                dirty = True
            if rec.get('chat_verified_at') != stamp and not rec.get('chat_verified_at'):
                rec['chat_verified_at'] = stamp
            if rec.get('chat_evidence') != 'strong':
                rec['chat_evidence'] = 'strong'
                rec['chat_evidence_at'] = stamp
                dirty = True
        elif new_state == 'weak':
            if rec.get('chat_verified') is not False:
                rec['chat_verified'] = False
                dirty = True
            if rec.get('chat_evidence') != 'weak':
                rec['chat_evidence'] = 'weak'
                rec['chat_evidence_at'] = stamp
                dirty = True
        elif new_state == 'missing':




            if rec.get('chat_state') != 'missing':
                rec['chat_state'] = 'missing'
                rec['chat_state_at'] = stamp
                missing_marked += 1
        if dirty:
            changed += 1



    if changed or missing_marked:
        try:
            tmp = path + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
        except Exception as e:
            print('[核验] ⚠ 台账回写失败: %s' % e)

    return {
        'verified': len([v for v in conv.values() if v == 'verified']),
        'weak': len([v for v in conv.values() if v == 'weak']),
        'missing': len([v for v in conv.values() if v == 'missing']),
        'missing_marked': missing_marked,
        'changed': changed,
    }


_SCROLL_JS = ("(function(){var e=document.scrollingElement||document.documentElement;"
              "if(!e){return 'no';}e.scrollTop=e.scrollHeight;"
              "window.scrollTo(0,e.scrollHeight);return 'ok';})()")


def read_conversations(with_scroll=True, scroll_rounds=3):







    from scripts import deliver_engine as de
    origin = ''
    try:
        origin = de.evaluate('location.href') or ''
    except Exception:
        origin = ''
    merged = []
    seen = set()
    try:
        de.evaluate("location.href='%s'; 'go'" % CHAT_URL)
        time.sleep(3.5)
        rounds = max(1, int(scroll_rounds or 1) + 1) if with_scroll else 3
        for _r in range(rounds):
            raw = de.evaluate(_LIST_JS) or ''
            for row in parse_rows(raw):
                key = (row.get('who') or '', row.get('body') or '')[:80]
                if key in seen:
                    continue
                seen.add(key)
                merged.append(row)
            if merged and _r >= rounds - 1:
                break
            if with_scroll:
                try:
                    de.evaluate(_SCROLL_JS)
                except Exception:
                    pass
            time.sleep(1.2)
    except Exception:
        pass
    finally:
        if origin and origin != CHAT_URL:
            try:
                de.evaluate("location.href='%s'; 'back'" % origin)
                time.sleep(1.5)
            except Exception:
                pass
    return merged


def _config():
    cfg = {'enabled': True, 'limit': 0}
    try:
        from scripts.profile_loader import get_profile
        prof = get_profile() or {}
        sect = prof.get('chat_verify') if isinstance(prof, dict) else None
        if isinstance(sect, dict):
            for key in cfg:
                if sect.get(key) is not None:
                    cfg[key] = sect[key]
    except Exception:
        pass
    try:
        cfg['enabled'] = bool(cfg['enabled'])


        _lim = int(cfg['limit'])
    except Exception:
        cfg = {'enabled': True, 'limit': 0}
        return cfg
    cfg['limit'] = 0 if _lim <= 0 else min(60, _lim)
    return cfg


def run(work_dir, limit=0, force=False):

    cfg = _config()
    if not cfg.get('enabled') and not force:
        print('[核验] 已在画像中关闭会话核验，跳过')
        return {'skipped': True, 'reason': 'disabled'}
    if limit and limit > 0:
        take = int(limit)
    else:


        take = int(cfg.get('limit') or 0)

    succ = load_recent_success(work_dir, take)
    if not succ:
        print('[核验] 台账中没有可核验的成功投递记录')
        return {'skipped': True, 'reason': 'no_success_record'}

    companies, times = load_companies(work_dir)
    fallback = load_delivered_companies(work_dir)
    entries = []
    for rec in succ:
        jid = rec.get('jobId') or ''
        entries.append({
            'jobId': jid,
            'title': rec.get('title') or '',
            'company': companies.get(jid, '') or fallback.get(jid, ''),
            'ts': times.get(jid, ''),
            'deliver_detail': rec.get('deliver_detail') or '',
        })

    rows = read_conversations()


    if not rows:
        print('[核验] ⚠ 未能读到任何会话行（消息页可能未加载完成/被登录墙拦截），'
              '本次核验中止，台账未改动')
        return {'skipped': True, 'reason': 'no_conversation_rows',
                'conversation_rows': 0, 'total': len(entries)}
    items = match_entries(entries, rows)



    if rows and len(rows) < len(entries):
        for _it in items:
            if _it.get('state') == 'missing':
                _it['state'] = 'unverified'
                _it['evidence'] = 'none'
                _it['reason'] = ('会话列表仅读到 %d 条（待核 %d 条），疑似未加载完整，'
                                 '本次不判为缺失' % (len(rows), len(entries)))
    matched = [i for i in items if i.get('matched')]
    anonymous = [i for i in items if not i.get('matched') and i.get('anonymous')]


    missing = [i for i in items if i.get('state') == 'missing']
    unmatched = [i for i in items if i.get('state') == 'unverified' and not i.get('anonymous')]
    undelivered = [i for i in matched if not i.get('delivered')]
    writeback = write_back_verified(work_dir, items)

    _sd = {'verified': 0, 'weak': 0, 'missing': 0, 'unverified': 0}
    for _i in items:
        _k = _i.get('state') or ('verified' if (_i.get('matched') and _i.get('delivered'))
                                 else 'weak' if _i.get('matched')
                                 else 'unverified' if _i.get('anonymous') else 'missing')
        _sd[_k] = _sd.get(_k, 0) + 1
    result = {
        'checked_at': time.strftime('%Y-%m-%d %H:%M:%S'),
        'total': len(items),
        'matched': len(matched),
        'missing': len(missing),
        'anonymous': len(anonymous),
        'undelivered': len(undelivered),
        'conversation_rows': len(rows),
        'verified_job_count': writeback.get('verified', 0),
        'writeback_changed': writeback.get('changed', 0),
        'state_dist': _sd,
        'unmatched': len(unmatched),
        'items': items,
    }
    if missing:
        result['rows_sample'] = [r.get('raw', '')[:140] for r in rows[:12]]
    try:
        path = os.path.join(work_dir, 'chat_verify.json')
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except Exception as e:
        print('[核验] ⚠ 结果写入失败: %s' % e)

    print('[核验] 会话核验: 待核 %d 条 | 命中 %d | 未命中 %d | 匿名未比中 %d | 无送达标记 %d'
          % (result['total'], result['matched'], result['missing'],
             result['anonymous'], result['undelivered']))
    if result['writeback_changed']:
        print('[核验] 已把会话佐证回写台账 %d 条' % result['writeback_changed'])
    for it in missing[:10]:
        print('[核验]   ✗ %s | %s | %s' % (it.get('title'), it.get('company') or '(公司名缺失)', it.get('reason')))
    for it in unmatched[:10]:
        print('[核验]   ? %s | %s | 未能比对（不判缺失）'
              % (it.get('title'), it.get('company') or '(公司名缺失)'))
    for it in anonymous[:10]:
        print('[核验]   ~ 匿名公司未能比对: %s | %s' % (it.get('title'), it.get('company')))
    for it in undelivered[:10]:
        print('[核验]   ! 未标送达: %s | %s' % (it.get('title'), it.get('company')))
    return result