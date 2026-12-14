# -*- coding: utf-8 -*-
"""decision.json 结构化校验与证据核对。"""














import json
import os
import re
import sys
import time
import unicodedata

def _import_rules_loader():






    import importlib
    _err = None
    for _mod in ("scripts.rules_loader", "rules_loader"):
        try:
            return importlib.import_module(_mod)
        except Exception as _e:
            _err = _e
    try:
        sys.stderr.write("[warn] rules_loader 不可用，已回退内置默认值: %s\n" % _err)
    except Exception:
        pass
    return None


rules_loader = _import_rules_loader()

__version__ = "1.1.0"
__updated__ = "2026-11-30"



AUDIT_SCHEMA_VERSION = 2

SUB_FIELDS = ["location", "function", "salary", "direction"]
SUB_LABELS = {
    "location": "工作地点",
    "function": "岗位职能",
    "salary": "薪资",
    "direction": "方向",
}
VALID_DECISIONS = {"APPROVE", "REJECT", "NEED_JD"}
VALID_VERDICTS = {"PASS", "REJECT", "UNKNOWN"}

_PUNCT_MAP = {
    "，": ",", "。": ".", "；": ";", "：": ":", "（": "(", "）": ")",
    "！": "!", "？": "?", "、": ",", "\u3000": " ", "“": '"', "”": '"',
    "‘": "'", "’": "'", "—": "-", "～": "~", "【": "[", "】": "]",
}


def normalize(text):

    if not text:
        return ""
    t = unicodedata.normalize("NFKC", str(text))
    for a, b in _PUNCT_MAP.items():
        t = t.replace(a, b)
    t = "".join(t.split())
    return t.lower()


def evidence_hit(evidence, jd_text):

    ev = normalize(evidence)
    jd = normalize(jd_text)
    if not ev or not jd:
        return False, len(ev)
    return (ev in jd), len(ev)


def _min_chars(field=None):
    if rules_loader:
        return rules_loader.evidence_min_chars(field)
    return 15






_SALARY_EV_PAT = re.compile(
    r"\d+(?:\.\d+)?\s*[-~至]\s*\d+(?:\.\d+)?\s*[kK千万wW元]"
    r"|\d+(?:\.\d+)?\s*[kK千万wW]"
    r"|面议|薪资面谈"
)


def _ev_len_ok(field, ev, ev_len, min_chars):











    if ev_len >= min_chars:
        return True
    if not ev:
        return False
    if field == "salary":
        return bool(_SALARY_EV_PAT.search(str(ev)))
    return False


def _clip_ev(ev, limit=160):

    s = str(ev or "").strip()
    return s if len(s) <= limit else s[:limit] + "…"


def gate_mode(explicit=None):










    if explicit:
        return str(explicit).lower()
    env = os.environ.get("BOSS_DECISION_GATE", "").strip().lower()
    if env in ("off", "shadow", "enforce"):
        return env
    if rules_loader:
        m = rules_loader.gate_mode_default()
        if m in ("off", "shadow", "enforce"):
            return m




    return "off"



REQUIRED_FIELDS = ("decision", "prompt_version")
SUB_KEYS = ("location", "function", "salary", "direction")


def build_evidence_corpus(jd_data):










    if not isinstance(jd_data, dict):
        return ""
    parts = []

    def _add(value):
        text = str(value or "").strip()
        if text and text not in parts:
            parts.append(text)

    _add(jd_data.get("jd_text"))
    full = jd_data.get("jd_full")
    if isinstance(full, dict):
        _add(full.get("full_text"))
        _add(full.get("jd_text"))
        for key in ("city", "area", "district", "address", "work_address",
                    "location", "salary_decrypted", "salary", "job_title", "company"):
            _add(full.get(key))


    surface = jd_data.get("surface_info")
    if isinstance(surface, dict):
        for key in ("city", "area", "district", "address", "salary",
                    "title", "company", "job_title"):
            _add(surface.get(key))
    for key in ("title", "company", "salary", "salary_decrypted", "city",
                "area", "district", "address", "job_title", "job_company"):
        _add(jd_data.get(key))
    return "\n".join(parts)


def missing_fields(decision_data):

    miss = [k for k in REQUIRED_FIELDS if not decision_data.get(k)]
    sub = decision_data.get("sub") or {}
    if not isinstance(sub, dict):
        miss.append("sub(非dict)")
    else:
        miss += ["sub.%s" % k for k in SUB_KEYS if not sub.get(k)]
    if not decision_data.get("evidence"):
        miss.append("evidence")
    return miss


def validate(decision_data, jd_text, mode=None, audit_dir=None, job_id="", job_meta=None):












    mode = gate_mode(mode)




    job_meta = job_meta if isinstance(job_meta, dict) else {}
    errors, warnings, ev_errors = [], [], []
    min_chars_default = _min_chars()








    if mode == "off":
        return {
            "ok": True,
            "errors": [],
            "warnings": [],
            "mode": "off",
            "evidence_ok": True,
            "forced_decision": None,
            "sub_report": {},
            "prompt_version": str(decision_data.get("prompt_version", "") or "")
            if isinstance(decision_data, dict) else "",
            "missing_fields": [],
            "original_decision": "",
            "original_reason": "",
            "job_index": job_meta.get("index", ""),
            "job_title": job_meta.get("title", ""),
            "job_company": job_meta.get("company", ""),
        }

    if not isinstance(decision_data, dict):
        return {
            "ok": False, "errors": ["decision.json 不是 JSON 对象"], "warnings": [],
            "mode": mode, "evidence_ok": False, "forced_decision": "REJECT", "sub_report": {},
            "missing_fields": list(REQUIRED_FIELDS) + ["sub.%s" % k for k in SUB_KEYS] + ["evidence"],
        }

    decision = str(decision_data.get("decision", "")).upper()
    if decision not in VALID_DECISIONS:
        errors.append("decision 取值非法: %r（应为 APPROVE/REJECT/NEED_JD）" % decision)

    sub = decision_data.get("sub") or {}
    sub_report = {}
    evidence_ok = True

    if decision == "APPROVE":
        if not isinstance(sub, dict) or not sub:
            errors.append("APPROVE 缺少 sub 子判定块（需含 location/function/salary/direction）")
            evidence_ok = False
        else:
            for f in SUB_FIELDS:
                item = sub.get(f)
                label = SUB_LABELS[f]
                if not isinstance(item, dict):
                    errors.append("缺少子判定 %s（%s）" % (f, label))
                    evidence_ok = False
                    continue
                verdict = str(item.get("verdict", "")).upper()
                ev = str(item.get("evidence", "") or "")
                if verdict not in VALID_VERDICTS:
                    errors.append("%s 的 verdict 非法: %r" % (label, verdict))
                    evidence_ok = False
                hit, ev_len = evidence_hit(ev, jd_text)
                min_chars = _min_chars(f)
                len_ok = _ev_len_ok(f, ev, ev_len, min_chars)
                item_ok = bool(ev) and hit and len_ok
                if not ev:
                    ev_errors.append("%s 未提供 evidence（须引用 JD 原句）" % label)
                elif not len_ok:
                    ev_errors.append("%s 的 evidence 仅 %d 字，低于下限 %d 字" % (label, ev_len, min_chars))
                elif not hit:
                    ev_errors.append("%s 的 evidence 未在 JD 原文中命中（疑似编造）" % label)
                if verdict == "REJECT" and item_ok:

                    ev_errors.append("%s 子判定为 REJECT，整体却 APPROVE（自相矛盾）" % label)
                evidence_ok = evidence_ok and item_ok
                sub_report[f] = {
                    "label": label, "verdict": verdict, "evidence_len": ev_len,
                    "hit": hit, "ok": item_ok, "evidence": _clip_ev(ev),
                }
    elif decision == "REJECT":
        if not str(decision_data.get("reason", "")).strip():
            errors.append("REJECT 必须给出 reason")



        sub = sub if isinstance(sub, dict) else {}
        neg_fields = []
        any_hit = False
        for f in SUB_FIELDS:
            item = sub.get(f)
            if not isinstance(item, dict):
                continue
            verdict = str(item.get("verdict", "")).upper()
            ev = str(item.get("evidence", "") or "")
            hit, ev_len = evidence_hit(ev, jd_text) if ev else (False, 0)
            min_chars = _min_chars(f)
            len_ok = _ev_len_ok(f, ev, ev_len, min_chars)
            short = bool(ev) and not len_ok
            item_ok = bool(ev) and hit and len_ok
            any_hit = any_hit or item_ok
            if verdict == "REJECT":
                neg_fields.append(f)
            if ev and not item_ok:
                if short:
                    ev_errors.append("%s 的 evidence 仅 %d 字，低于下限 %d 字" % (SUB_LABELS[f], ev_len, min_chars))
                elif not hit:
                    ev_errors.append("%s 的 evidence 未在 JD 原文中命中（疑似编造）" % SUB_LABELS[f])
            sub_report[f] = {"label": SUB_LABELS[f], "verdict": verdict,
                             "evidence_len": ev_len, "hit": hit, "ok": item_ok,
                             "evidence": _clip_ev(ev)}

        if not sub_report:
            ev_errors.append("REJECT 未提供 sub 子判定（无法证明拒绝依据，建议按四项子判定标注）")
        else:



            for f in neg_fields:
                rep = sub_report.get(f, {})
                if rep.get("ok"):
                    continue
                if not rep.get("evidence"):
                    ev_errors.append("%s 判负但未给证据（拒绝依据不可追溯）" % SUB_LABELS[f])
                elif rep.get("hit"):
                    ev_errors.append("%s 判负但证据过短（%d 字），拒绝依据需引足 JD 原句"
                                     % (SUB_LABELS[f], rep.get("evidence_len", 0)))
                else:
                    ev_errors.append("%s 判负但证据未命中 JD 原文（拒绝依据疑似编造）" % SUB_LABELS[f])
            if not any_hit and not neg_fields:
                ev_errors.append("REJECT 无任何子判定命中 JD 原文（拒绝依据不可追溯）")
    else:
        pass





    original_decision = str(decision_data.get("decision", "")).upper()
    if mode == "enforce":
        ok = (not errors) and (evidence_ok or decision != "APPROVE")
    else:
        ok = not errors
        warnings.extend(ev_errors)
        if ev_errors:
            warnings.append("shadow 模式：本轮不拦截，仅记录（先修提示词，满一周再看无证据占比）")

    forced = ("REJECT" if not ok and mode == "enforce" else None)
    if ok and ev_errors and mode == "enforce":
        warnings.extend(ev_errors)




    report_errors = list(errors) + (list(ev_errors) if (mode == "enforce" and not ok) else [])

    report = {
        "ok": ok,
        "errors": report_errors,
        "warnings": warnings,
        "mode": mode,
        "evidence_ok": evidence_ok,
        "forced_decision": forced,
        "sub_report": sub_report,
        "prompt_version": str(decision_data.get("prompt_version", "") or ""),

        "missing_fields": missing_fields(decision_data),


        "original_decision": original_decision if forced else "",
        "original_reason": (str(decision_data.get("reason", "") or "") if forced else ""),
        "job_index": job_meta.get("index", ""),
        "job_title": job_meta.get("title", ""),
        "job_company": job_meta.get("company", ""),
    }
    if audit_dir:
        audit_write(audit_dir, job_id, decision, report, mode=mode)
    return report


def resolve_audit_job_meta(index, jobs, cur_jd):








    cur = cur_jd if isinstance(cur_jd, dict) else {}
    job = {}
    try:
        idx = int(index)
    except (TypeError, ValueError):
        idx = 0
    if isinstance(jobs, list) and 1 <= idx <= len(jobs):
        job = jobs[idx - 1] if isinstance(jobs[idx - 1], dict) else {}
    job_id = str(job.get("jobId") or "").strip() or str(cur.get("jobId") or "").strip()


    same_job = bool(job_id) and job_id == str(cur.get("jobId") or "").strip()
    meta = {
        "index": idx if job else cur.get("index", ""),
        "title": job.get("title") or (cur.get("title", "") if same_job else ""),
        "company": job.get("company") or (cur.get("company", "") if same_job else ""),
    }
    return job_id, meta


def _audit_rule_row_exists(audit_dir, job_id, job_index, kind):




    path = os.path.join(audit_dir, "decision_audit.jsonl")
    if not os.path.exists(path):
        return False
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except Exception:
                    continue
                if not isinstance(row, dict):
                    continue
                if row.get("rule_kind") != kind:
                    continue



                if job_id:
                    if row.get("jobId") == job_id:
                        return True
                    continue
                if str(row.get("job_index")) == str(job_index):
                    return True
    except Exception:
        return False
    return False


def audit_rule_decision(audit_dir, job_id, decision, reason, kind="rule_skip", job_meta=None):










    job_meta = job_meta if isinstance(job_meta, dict) else {}
    if _audit_rule_row_exists(audit_dir, job_id, job_meta.get("index", ""), kind):
        return False
    report = {
        "ok": True,
        "evidence_ok": None,
        "mode": "rules_prefilter",
        "warnings": [reason] if reason else [],
        "errors": [],
        "forced_decision": None,
        "missing_fields": [],
        "sub_report": {},


        "prompt_version": "rules_prefilter",
        "job_index": job_meta.get("index", ""),
        "job_title": job_meta.get("title", ""),
        "job_company": job_meta.get("company", ""),
        "rule_kind": kind,
        "rule_reason": reason,
        "original_decision": "",
        "original_reason": "",
    }
    return audit_write(audit_dir, job_id, decision, report)


def audit_write(audit_dir, job_id, decision, report, mode=None):





    if gate_mode(mode) == "off":
        return None
    try:
        if not os.path.isdir(audit_dir):
            os.makedirs(audit_dir, exist_ok=True)
        path = os.path.join(audit_dir, "decision_audit.jsonl")
        row = {
            "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
            "jobId": job_id,

            "job_index": report.get("job_index", ""),
            "job_title": report.get("job_title", ""),
            "job_company": report.get("job_company", ""),
            "decision": decision,


            "effective_decision": report.get("forced_decision") or decision,
            "mode": report.get("mode"),
            "ok": report.get("ok"),
            "evidence_ok": report.get("evidence_ok"),
            "prompt_version": report.get("prompt_version", ""),
            "errors": report.get("errors", []),
            "warnings": report.get("warnings", []),
            "forced_decision": report.get("forced_decision"),
            "original_decision": report.get("original_decision", ""),
            "original_reason": report.get("original_reason", ""),
            "missing_fields": report.get("missing_fields", []),


            "rule_kind": report.get("rule_kind", ""),
            "rule_reason": report.get("rule_reason", ""),
            "sub": report.get("sub_report", {}),
            "schema_version": AUDIT_SCHEMA_VERSION,
        }
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return True
    except Exception as e:
        sys.stderr.write("[decision_schema] audit 写入失败: %s\n" % e)
        return False


def summarize_audit(audit_dir):

    path = os.path.join(audit_dir, "decision_audit.jsonl")
    total = approve = approve_no_ev = 0
    if not os.path.exists(path):
        return {"total": 0, "approve": 0, "approve_no_evidence": 0, "approve_no_evidence_ratio": 0.0}
    with open(path, "r", encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except Exception:
                continue
            total += 1
            if str(row.get("decision", "")).upper() == "APPROVE":
                approve += 1
                if not row.get("evidence_ok"):
                    approve_no_ev += 1
    ratio = round(approve_no_ev / approve, 4) if approve else 0.0
    return {
        "total": total, "approve": approve, "approve_no_evidence": approve_no_ev,
        "approve_no_evidence_ratio": ratio,
    }






_JD = (
    "岗位职责：负责酒店民宿在抖音、携程等平台的运营，统筹千川信息流投放与私域承接；"
    "工作地点：杭州西湖区；薪资范围 7-9K；要求有文旅景区或酒店集团运营经验。"
)

_CASES = [
    ("全项合格", {
        "decision": "APPROVE",
        "sub": {
            "location": {"verdict": "PASS", "evidence": "工作地点：杭州西湖区；薪资范围 7-9K"},
            "function": {"verdict": "PASS", "evidence": "负责酒店民宿在抖音、携程等平台的运营，统筹千川信息流投放"},
            "salary": {"verdict": "PASS", "evidence": "薪资范围 7-9K；要求有文旅景区或酒店集团运营经验"},
            "direction": {"verdict": "PASS", "evidence": "要求有文旅景区或酒店集团运营经验"},
        },
        "prompt_version": "2026-11-19.1",
    }, True),
    ("证据编造", {
        "decision": "APPROVE",
        "sub": {
            "location": {"verdict": "PASS", "evidence": "工作地点：杭州钱江新城核心商务区"},
            "function": {"verdict": "PASS", "evidence": "负责酒店民宿在抖音、携程等平台的运营"},
            "salary": {"verdict": "PASS", "evidence": "薪资范围 7-9K"},
            "direction": {"verdict": "PASS", "evidence": "要求有文旅景区或酒店集团运营经验"},
        },
    }, False),




    ("证据过短", {
        "decision": "APPROVE",
        "sub": {
            "location": {"verdict": "PASS", "evidence": "杭州"},
            "function": {"verdict": "PASS", "evidence": "酒店民宿"},
            "salary": {"verdict": "PASS", "evidence": "薪资"},
            "direction": {"verdict": "PASS", "evidence": "文旅景区"},
        },
    }, False),
    ("缺子判定", {
        "decision": "APPROVE",
        "sub": {"location": {"verdict": "PASS", "evidence": "工作地点：杭州西湖区"}},
    }, False),
    ("REJECT 无理由", {"decision": "REJECT"}, False),
    ("REJECT 有理由", {"decision": "REJECT", "reason": "岗类为剪辑，不匹配"}, True),
]


def _selftest():
    print("=" * 64)
    print("decision_schema 自检（enforce 模式）")
    print("=" * 64)
    fails = 0
    for name, data, expect in _CASES:
        rep = validate(data, _JD, mode="enforce")
        got = bool(rep["ok"])
        flag = "PASS" if got == expect else "FAIL"
        if got != expect:
            fails += 1
        print("[%s] %-10s ok=%-5s 期望=%-5s forced=%s" % (flag, name, got, expect, rep["forced_decision"]))
        if got != expect or got:
            for e in rep["errors"][:2]:
                print("         · " + e)

    rep = validate(_CASES[1][1], _JD, mode="shadow")
    shadow_ok = rep["ok"] is True and rep["mode"] == "shadow"
    print("[%s] shadow-不拦截 ok=%s warnings=%d" % ("PASS" if shadow_ok else "FAIL", rep["ok"], len(rep["warnings"])))
    if not shadow_ok:
        fails += 1
    print("-" * 64)
    print("自检结果：%s（失败 %d 项）" % ("全部通过" if fails == 0 else "存在失败", fails))
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    else:
        print("decision.json 结构化校验与证据核对。")