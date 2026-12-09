#!/usr/bin/env python3























import os
import re

try:
    from scripts.profile_loader import USER_PROFILE, MIN_SALARY_K, TARGET_CITY
except Exception:
    USER_PROFILE, MIN_SALARY_K, TARGET_CITY = {}, 0, ""







HARD_EXCLUDE_TITLE = [

    "餐饮", "餐厅经理", "后厨", "厨师", "厨工",
    "餐饮服务员", "传菜", "洗碗", "火锅", "烧烤", "奶茶店", "饮品店", "烘焙店",


    "网咖", "网吧", "电竞馆", "网管", "麻将", "台球",

    "助理", "实习生", "实习", "管培实习生",
]





CORE_INDUSTRY_WORDS = [
    "文旅", "酒店", "民宿", "景区", "度假", "乐园", "泛娱乐", "娱乐", "MCN",
    "票务", "内容", "新媒体", "AI", "人工智能", "大模型", "OTA", "公寓", "营地", "康养",
]


CORE_INDUSTRY_EXTRA = ["OTA", "民宿", "度假", "公寓", "旅游", "酒店集团", "客房", "前厅部"]


RETAIN_SIGNALS = [
    "酒店", "民宿", "文旅", "景区", "度假", "公寓", "营地", "康养",
    "会所", "集团", "综合体", "商业管理", "物业",
]


BASE_TITLE_EXCLUDE = [
    "保安", "保洁", "服务员", "收银员", "理货员", "搬运", "分拣员", "配送员",
    "外卖骑手", "网约车", "快递员", "司机", "地推", "拉新", "家教", "兼职",
    "日结", "小时工", "纯销售", "销售代表", "销售专员", "销售顾问", "房产中介",
    "保健品会销", "主播", "娱乐主播", "带货主播", "招聘顾问", "RPO",
]




DIRECTION_WORDS = [
    "运营", "投放", "投流", "直播", "电商", "私域", "社群", "增长", "策划",
    "店长", "经理", "主管", "总监", "渠道", "销售",
]

JOB_TYPE_EXCLUDE = [
    "拍剪", "剪辑", "后期制作", "后期剪辑", "视频制作", "短视频制作",
    "摄像", "摄影", "美工", "平面设计", "视觉设计", "UI设计", "插画",
    "AI训练师", "训练师", "数据标注", "标注员", "内容审核",
]







FUNCTION_EXCLUDE_HARD = [

    "演员", "演艺", "舞蹈", "歌手", "驻唱", "主持", "NPC", "npc", "模特",
    "群众演员", "替身", "妆造", "化妆师",

    "服务员", "店员", "导购", "收银", "迎宾", "传菜", "客房服务", "管家",
    "观光车", "售票", "检票", "安保", "保安", "保洁", "司机", "泊车", "炊事",

    "财务", "会计", "出纳", "审计", "税务", "人事", "招聘专员", "行政",
    "法务", "前台", "文员", "档案", "采购", "人力资源", "HRBP", "HR（", "HR(", "综合服务HR",

    "后勤", "园务", "保育", "幼教", "幼儿园", "宿管", "校医", "食堂", "配餐",
    "物业经理", "仓管", "库管", "维修工", "设备维修", "水电工",
]








BIZ_SALES_HARD = ["销售", "招商", "渠道经理", "拓展经理"]

BIZ_SALES_PATTERN = re.compile(r"(?<!电子)商务|(?<![a-zA-Z])BD(?![a-zA-Z])|bd经理")

LIVE_RECRUIT_PATTERN = re.compile(
    r"个播|团播|公会|签约|保底|招募|才艺主播|颜值主播|娱乐主播|主播招募|扶持")



LEVEL_MISMATCH = ["总监", "副总", "副总裁", "VP", "vp", "总经理", "合伙人", "首席", "总负责人"]




FIELD_EXEC = ["商场营运", "商场运营", "门店营运", "现场营运", "营运专员", "营运主管",
              "营运经理", "督导", "巡检", "店务", "卖场", "现场管理", "楼层管理"]



OPERATION_FUNCTIONS = [
    "运营", "策划", "管理", "主管", "经理", "专员", "店长", "操盘", "内容",
    "编辑", "增长", "投放", "投流", "产品", "营销", "市场", "品牌", "活动",
    "项目", "统筹", "执行", "策划师", "储备干部", "负责人",
]



LOW_BARRIER_SIGNALS = [
    "可无经验", "无经验可", "接受小白", "接受新人", "小白可", "应届可",
    "包住宿", "包吃住", "学历不限", "经验不限", "急招", "当天上岗",
]





PLANNING_WORD = "策划"
PLANNING_INDUSTRY_EXCLUDE = [
    "游戏", "系统策划", "数值", "关卡", "战斗策划", "玩法", "文案策划",
    "建筑", "室内设计", "景观", "规划设计", "城市规划", "家装", "工装", "空间设计",
    "UI", "交互设计", "原画", "剧情", "引擎",
]


CITY_WHITELIST_EXTRA = ["新加坡", "香港", "澳门", "日本", "东京", "大阪", "京都"]


CITY_NAMES = [
    "宁波", "温州", "绍兴", "嘉兴", "湖州", "金华", "台州", "丽水", "衢州", "舟山",
    "义乌", "慈溪", "余姚", "诸暨", "海宁", "桐乡",
    "上海", "北京", "深圳", "广州", "南京", "苏州", "无锡", "常州", "南通", "徐州",
    "扬州", "合肥", "武汉", "成都", "重庆", "西安", "长沙", "郑州", "天津", "青岛",
    "济南", "烟台", "厦门", "福州", "泉州", "南昌", "昆明", "贵阳", "南宁", "海口",
    "三亚", "沈阳", "大连", "哈尔滨", "长春", "石家庄", "太原", "乌鲁木齐", "兰州",
    "银川", "西宁", "呼和浩特", "珠海", "东莞", "佛山", "中山", "惠州", "汕头",
    "保定", "廊坊", "洛阳", "襄阳", "宜昌", "株洲", "唐山", "赣州", "桂林",
]


LOCATION_MARKERS = ["上班", "工作地", "工作地点", "工作城市", "驻场", "派驻", "常驻", "驻"]


C_EXCLUDE_COMPANY = [
    "人力资源", "人力", "劳务", "外包服务", "众包",
]







C_HEADHUNTER_COMPANY = [
    "猎头", "猎聘", "人才服务", "人才中介",
    "RPO", "招聘服务",
]


TRAINING_ORG = [
    "培训", "教育科技", "职业培训", "驾培", "驾校", "专修学院", "技工学校",
    "考研", "公考", "留学中介",
]


NON_MONTHLY_SALARY = ["元/天", "元/时", "元/周", "元/小时", "元/次"]






ANON_COMPANY_PATTERN = re.compile(
    r"^(某|某某)"
    r"|某(大型|知名|中型|小型|上市|公司|集团|企业)"
    r"|^(知名|大型|上市)")


SALARY_RANGE = re.compile(r"(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*[Kk千]")
SALARY_SINGLE = re.compile(r"(\d+(?:\.\d+)?)\s*[Kk千]")






try:
    from scripts import rules_loader as _rules
except Exception:
    try:
        from scripts import rules_loader as _rules
    except Exception:
        try:
            import rules_loader as _rules
        except Exception:
            _rules = None

RULES_SOURCE = "builtin-fallback"
if _rules:
    _st = _rules.status()
    if _st.get("loaded"):
        RULES_SOURCE = "rules.json@%s" % _st.get("version", "?")
    _jt = _rules.job_type_exclude()
    if _jt:
        JOB_TYPE_EXCLUDE = _jt
    _loc = _rules.location_block() or {}
    if _loc.get("whitelist_extra"):
        CITY_WHITELIST_EXTRA = list(_loc["whitelist_extra"])
    if _loc.get("markers"):
        LOCATION_MARKERS = list(_loc["markers"])
    if _loc.get("city_names"):
        CITY_NAMES = list(_loc["city_names"])


def parse_salary_min_k(salary):

    if not salary:
        return 0
    s = str(salary).replace("·", " ").replace("薪", "")
    m = SALARY_RANGE.search(s)
    if m:
        return float(m.group(1))
    m = SALARY_SINGLE.search(s)
    if m:
        return float(m.group(1))
    return 0


def parse_salary_max_k(salary):

    if not salary:
        return 0
    s = str(salary).replace("·", " ").replace("薪", "")
    m = SALARY_RANGE.search(s)
    if m:
        return float(m.group(2))
    m = SALARY_SINGLE.search(s)
    if m:
        return float(m.group(1))
    return 0


def city_from_title(title, target_city=""):












    if not title:
        return ""
    allow = set(CITY_WHITELIST_EXTRA)
    if target_city:
        allow.add(str(target_city))

    def _ok(c):
        return c not in allow


    for m in LOCATION_MARKERS:
        if target_city and f"{m}{target_city}" in title:
            return ""


    for m in LOCATION_MARKERS:
        for c in CITY_NAMES:
            if not _ok(c):
                continue
            if f"{m}{c}" in title or f"{m}：{c}" in title or f"{m}:{c}" in title:
                return c


    for seg in re.findall(r"[（(【\[]([^）)】\]]{1,14})[）)】\]]", str(title)):
        for c in CITY_NAMES:
            if c in seg and _ok(c):
                return c


    if target_city and target_city in title:
        return ""
    for c in CITY_NAMES:
        if c in title and _ok(c):
            return c
    return ""


def remote_city_from_text(text, target_city=""):






    if not text or not target_city:
        return ""
    body = str(text)
    allow = set(CITY_WHITELIST_EXTRA)
    allow.add(str(target_city))
    for m in LOCATION_MARKERS:
        for c in CITY_NAMES:
            if c in allow:
                continue
            if f"{m}{c}" in body or f"{m}：{c}" in body or f"{m}:{c}" in body:
                return c
    for c in CITY_NAMES:
        if c in allow:
            continue
        if f"在{c}办公" in body or f"在{c}上班" in body:
            return c

    for m in re.finditer(r"base\s*地?\s*[：: ]?\s*([\u4e00-\u9fa5]{2,4})", body, flags=re.I):
        seg = m.group(1)
        for c in CITY_NAMES:
            if c in allow or c not in seg:
                continue
            return c
    return ""


def _profile(profile=None):
    return profile if profile is not None else USER_PROFILE


def _hit(text, words):
    if not text:
        return []
    return [w for w in words if w and w in text]
















OFF_DIRECTION_DEFAULT = ()


def _rule_screen_impl(job, profile=None):










    p = _profile(profile)
    title = str(job.get("title") or "")
    company = str(job.get("company") or "")
    salary = str(job.get("salary") or "")
    industry = str(job.get("industry") or "")
    city = str(job.get("city") or "")

    min_salary_k = p.get("min_salary_k", MIN_SALARY_K) or 0
    target_city = p.get("target_city", TARGET_CITY) or ""


    hit = _hit(salary, NON_MONTHLY_SALARY)
    if hit:
        return {"verdict": "REJECT", "reason": f"非月薪薪资「{salary[:14]}」", "rule": "非月薪"}


    hit = _hit(title, HARD_EXCLUDE_TITLE)
    if hit:
        retain = _hit(title, RETAIN_SIGNALS)
        if retain and any(w in hit for w in ("餐饮", "火锅", "烧烤", "后厨", "厨师", "厨工", "饮品店", "烘焙店")):
            return {"verdict": "REVIEW",
                    "reason": f"餐饮类但含住宿文旅信号「{'/'.join(retain[:2])}」，需语义判断",
                    "rule": "餐饮误杀保护"}
        return {"verdict": "REJECT", "reason": f"标题含硬排除词「{'/'.join(hit[:2])}」", "rule": "标题硬排除"}


    extra_t = p.get("t_exclude") or []
    hit = _hit(title, BASE_TITLE_EXCLUDE + list(extra_t))
    if hit:
        return {"verdict": "REJECT", "reason": f"标题含低价值岗词「{'/'.join(hit[:2])}」", "rule": "标题硬排除"}



    if PLANNING_WORD in title:
        _pi = _hit(title, PLANNING_INDUSTRY_EXCLUDE)
        if _pi:
            _pretain = _hit(title, RETAIN_SIGNALS)
            if _pretain:
                return {"verdict": "REVIEW",
                        "reason": f"策划岗含行业词「{'/'.join(_pi[:2])}」但含住宿文旅信号「{'/'.join(_pretain[:2])}」，需语义判断",
                        "rule": "策划行业反约束"}
            return {"verdict": "REJECT",
                    "reason": f"策划行业反约束「{'/'.join(_pi[:2])}」：非业务/运营策划方向",
                    "rule": "策划行业反约束"}


    hit = _hit(title, p.get("black_title") or [])
    if hit:
        return {"verdict": "REJECT", "reason": f"命中画像 black_title「{'/'.join(hit[:2])}」", "rule": "画像黑名单"}




    hit = _hit(title, JOB_TYPE_EXCLUDE)
    if hit:
        _dir = _hit(title, DIRECTION_WORDS)
        if _dir:
            return {"verdict": "REVIEW",
                    "reason": f"岗类词「{'/'.join(hit[:2])}」与方向词「{'/'.join(_dir[:2])}」共存，交语义层判定",
                    "rule": "岗类待判"}
        return {"verdict": "REJECT", "reason": f"标题含岗类排除词「{'/'.join(hit[:2])}」", "rule": "岗类排除"}




    hit = _hit(title, FUNCTION_EXCLUDE_HARD)
    if hit:
        return {"verdict": "REJECT",
                "reason": f"工种排除「{'/'.join(hit[:2])}」：非运营/策划方向",
                "rule": "工种排除"}


    _biz = _hit(title, BIZ_SALES_HARD)
    if not _biz:
        _m = BIZ_SALES_PATTERN.search(title or "")
        if _m:
            _biz = [_m.group(0)]
    if _biz:
        return {"verdict": "REJECT",
                "reason": f"商务销售岗「{'/'.join(_biz[:2])}」：非运营/策划方向",
                "rule": "商务销售排除"}


    _live = LIVE_RECRUIT_PATTERN.search(title or "")
    if _live:
        return {"verdict": "REJECT",
                "reason": f"直播招募/签约话术「{_live.group(0)}」",
                "rule": "直播招募排除"}


    extra_c = p.get("c_exclude") or []
    hit = _hit(company, C_EXCLUDE_COMPANY + list(extra_c))
    if hit:
        return {"verdict": "REJECT", "reason": f"公司名含中介词「{'/'.join(hit[:2])}」", "rule": "公司硬排除"}





    if p.get("prefer_no_headhunter", True):
        hit = _hit(company, C_HEADHUNTER_COMPANY)
        if hit:
            return {"verdict": "REJECT",
                    "reason": f"公司名含猎头/招聘代理词「{'/'.join(hit[:2])}」（画像 prefer_no_headhunter=true）",
                    "rule": "猎头排除（画像开关）"}
    if p.get("anon_company_forbidden") and ANON_COMPANY_PATTERN.match(company):
        return {"verdict": "REJECT", "reason": f"公司名匿名指代「{company[:12]}」", "rule": "匿名代招"}





    _black_ind = p.get("black_industry") or []
    hit = _hit(industry, _black_ind)
    if not hit and not industry and _black_ind:
        hit = _hit(company, _black_ind) or _hit(title, _black_ind)
        if hit:
            return {"verdict": "REJECT",
                    "reason": f"行业黑名单「{'/'.join(hit[:2])}」（industry 字段缺失，按公司名兜底）",
                    "rule": "行业黑名单"}
    if hit:
        return {"verdict": "REJECT", "reason": f"行业黑名单「{'/'.join(hit[:2])}」", "rule": "行业黑名单"}


    if p.get("training_org_rule"):
        hit = _hit(company, TRAINING_ORG) or _hit(title, TRAINING_ORG)
        if hit:
            return {"verdict": "REJECT", "reason": f"培训/教育机构「{'/'.join(hit[:2])}」", "rule": "培训机构排除"}



    if target_city:
        if city and target_city not in city:
            if not any(c in city for c in CITY_WHITELIST_EXTRA):
                return {"verdict": "REJECT", "reason": f"工作地点 {city}，非{target_city}", "rule": "城市不符"}
            _off_city = city_from_title(title, target_city)
            if _off_city:
                return {"verdict": "REJECT",
                        "reason": f"标题明示工作地点 {_off_city}，非{target_city}",
                        "rule": "城市不符"}
        elif city:
            _off_city = city_from_title(title, target_city)
            if _off_city:
                return {"verdict": "REJECT",
                        "reason": f"标题明示工作地点 {_off_city}，非{target_city}",
                        "rule": "城市不符"}
        else:


            _off_city = city_from_title(title, target_city)
            if _off_city:
                return {"verdict": "REJECT",
                        "reason": f"标题明示工作地点 {_off_city}，非{target_city}",
                        "rule": "城市不符"}
            if not any(w in (title or "") for w in ("驻外", "海外", "新加坡", "香港", "澳门", "日本")):
                return {"verdict": "REVIEW",
                        "reason": "工作地点未取证（city 字段缺失、标题无城市），需按 JD 原文核实",
                        "rule": "地点未取证"}



    if min_salary_k:
        smin = parse_salary_min_k(salary)
        smax = parse_salary_max_k(salary) or smin
        if smin and smax and smax < min_salary_k:
            return {"verdict": "REJECT",
                    "reason": f"薪资上限 {smax:g}K 低于门槛 {min_salary_k}K（{salary[:12]}）",
                    "rule": "薪资门槛"}
        if smin and smin < min_salary_k <= smax:


            _headroom = p.get("salary_headroom_k") or 0
            if _headroom and (smax - min_salary_k) < _headroom:
                return {"verdict": "REJECT",
                        "reason": (f"薪资 {smin:g}-{smax:g}K 上限仅越过门槛 {min_salary_k}K "
                                   f"不足 {_headroom:g}K，实盘谈不到门槛（{salary[:12]}）"),
                        "rule": "薪资勉强达标"}
            return {"verdict": "REVIEW",
                    "reason": f"薪资 {smin:g}-{smax:g}K 下限低于门槛，上限达标可谈",
                    "rule": "薪资可谈"}
        if not smin and salary and "面议" not in salary:
            return {"verdict": "REVIEW", "reason": f"薪资无法解析「{salary[:12]}」", "rule": "薪资待核"}
        if not smin and "面议" in salary:
            return {"verdict": "REVIEW", "reason": "面议薪资，需语义层确认", "rule": "面议"}






    _off_words = p.get("off_direction_words") or OFF_DIRECTION_DEFAULT
    _off_dir = _hit(title + " " + company + " " + industry, _off_words)
    if _off_dir:
        return {"verdict": "REJECT",
                "reason": f"非目标行业「{'/'.join(_off_dir[:2])}」（画像 off_direction_words，{title[:16]}）",
                "rule": "非目标行业"}










    _tags = []
    _lv = _hit(title, LEVEL_MISMATCH)
    if _lv:
        _tags.append(f"级别偏高「{_lv[0]}」")
    _fe = _hit(title, FIELD_EXEC)
    if _fe:
        _tags.append(f"零售/门店现场执行「{_fe[0]}」")
    if _tags:
        return {"verdict": "REVIEW",
                "reason": f"{'、'.join(_tags)}：需确认级别与职能匹配（{title[:16]}）",
                "rule": "级别现场岗"}




    core = list(p.get("core_prefer") or []) + CORE_INDUSTRY_EXTRA
    hay = title + " " + industry
    hit_core = _hit(hay, core)
    if not hit_core:

        _ind_hit = _hit(hay, CORE_INDUSTRY_WORDS)
        _fn_hit = _hit(title, OPERATION_FUNCTIONS)
        if _ind_hit and _fn_hit:
            hit_core = [f"{_ind_hit[0]}+{_fn_hit[0]}"]
    if hit_core:
        _fn = _hit(title, OPERATION_FUNCTIONS)
        _low = _hit(title, LOW_BARRIER_SIGNALS)
        if not _fn:
            return {"verdict": "REVIEW",
                    "reason": f"仅命中行业方向「{'/'.join(hit_core[:3])}」未见运营/策划职能词，交语义层判定",
                    "rule": "职能未取证"}
        if _low:
            return {"verdict": "REVIEW",
                    "reason": f"命中核心方向「{'/'.join(hit_core[:3])}」但标题含门槛放宽信号「{'/'.join(_low[:2])}」，需语义层甄别",
                    "rule": "低门槛待判"}
        return {"verdict": "PASS",
                "reason": f"命中核心方向「{'/'.join(hit_core[:3])}」+职能词「{'/'.join(_fn[:2])}」",
                "rule": "核心方向"}

    generic = p.get("generic_prefer") or []
    hit_gen = _hit(hay, generic)
    if hit_gen:
        return {"verdict": "REVIEW", "reason": f"命中泛方向「{'/'.join(hit_gen[:3])}」，需语义确认", "rule": "泛方向"}

    return {"verdict": "REVIEW", "reason": "与画像无显性交集，交语义层判定", "rule": "无交集"}












CRITICAL_RULES = ["城市不符", "地点未取证", "薪资门槛", "岗类排除", "薪资可谈"]


def critical_rules(profile=None):

    rules = list(CRITICAL_RULES)
    try:
        _p = profile if profile is not None else USER_PROFILE
        if (_p or {}).get("off_direction_words"):
            rules.append("非目标行业")
    except Exception:
        pass
    return rules

_RULE_STATS = {"calls": 0, "hits": {}, "verdicts": {}}


def _rule_registry():

    import re as _re
    names = _re.findall(r'"rule":\s*f?"([^"]+)"', open(__file__, "r", encoding="utf-8-sig").read())
    out = []
    for n in names:
        if n and n not in out:
            out.append(n)
    return out


def rule_screen(job, profile=None):

    res = _rule_screen_impl(job, profile)
    try:
        _RULE_STATS["calls"] += 1
        v = str(res.get("verdict", "?"))
        _RULE_STATS["verdicts"][v] = _RULE_STATS["verdicts"].get(v, 0) + 1
        r = str(res.get("rule", "?"))
        _RULE_STATS["hits"][r] = _RULE_STATS["hits"].get(r, 0) + 1
    except Exception:
        pass
    return res


def get_rule_stats():

    hits = dict(_RULE_STATS["hits"])
    registry = _rule_registry()
    zero = [r for r in registry if hits.get(r, 0) == 0]
    critical_zero = [r for r in critical_rules() if hits.get(r, 0) == 0]
    return {
        "source": RULES_SOURCE,
        "calls": _RULE_STATS["calls"],
        "verdicts": dict(_RULE_STATS["verdicts"]),
        "hits": hits,
        "registry": registry,
        "zero_trigger": zero,
        "critical_zero_trigger": critical_zero,
    }


def reset_rule_stats():
    _RULE_STATS["calls"] = 0
    _RULE_STATS["hits"] = {}
    _RULE_STATS["verdicts"] = {}


def report_rule_stats(verbose=True):

    st = get_rule_stats()
    if verbose:
        print("=" * 60)
        print("规则层触发统计  规则源: %s  调用 %d 次" % (st["source"], st["calls"]))
        print("=" * 60)
        for r in st["registry"]:
            n = st["hits"].get(r, 0)
            flag = "[红]零触发" if n == 0 else "        "
            print("  %s %-12s %d 次" % (flag, r, n))
        print("  判定分布: %s" % st["verdicts"])
    if st["calls"] > 0 and st["critical_zero_trigger"]:
        print("  ⚠ 关键规则零触发（规则可能已失效或未被执行）: %s" % "、".join(st["critical_zero_trigger"]))
    return st


def is_hard_reject(job, profile=None):

    return rule_screen(job, profile).get("verdict") == "REJECT"


if __name__ == "__main__":
    import json
    import sys
    payload = sys.stdin.read() if not sys.argv[1:] else sys.argv[1]
    try:
        data = json.loads(payload)
        jobs = data if isinstance(data, list) else [data]
    except Exception:
        print("用法: echo '[{...}]' | python job_filter.py")
        sys.exit(1)
    for j in jobs:
        r = rule_screen(j)
        print(f"[{r['verdict']:<6}] {j.get('title','')[:24]:<24} | {r['reason']}")