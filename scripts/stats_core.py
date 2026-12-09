#!/usr/bin/env python3























import json
try:
    from scripts.atomic_io import atomic_dump_json
except ImportError:
    from atomic_io import atomic_dump_json

import os
import time




try:
    from scripts.profile_loader import WORK_DIR
except Exception:
    WORK_DIR = os.environ.get("BOSS_WORK_DIR") or os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))
    if os.path.basename(WORK_DIR) == "scripts":
        WORK_DIR = os.path.dirname(WORK_DIR)

SERIAL_FILE = "serial_progress.json"
STREAM_FILE = "stream_progress.json"
UNIFIED_FILE = "delivery_unified.json"
SURFACE_FILE = "surface_cache.json"

_STATUS_RANK = {"success": 5, "failed": 4, "skipped": 3, "rejected": 2, "unknown": 1}





_CHAT_KEEP_FIELDS = ("chat_verified", "chat_verified_at",
                     "chat_evidence", "chat_evidence_at",
                     "chat_state", "chat_state_at",
                     "evidence_pending")





_EVIDENCE_KEEP_FIELDS = ("evidence_level", "evidence_shot", "evidence_shot_at",
                         "evidence_source")








CHAT_VERIFIED = "verified"
CHAT_WEAK = "weak"
CHAT_MISSING = "missing"
CHAT_UNVERIFIED = "unverified"
CHAT_STATES = (CHAT_VERIFIED, CHAT_WEAK, CHAT_MISSING, CHAT_UNVERIFIED)
_STATE_TO_EVIDENCE = {CHAT_VERIFIED: "strong", CHAT_WEAK: "weak",
                      CHAT_MISSING: "none", CHAT_UNVERIFIED: "none"}




_STATE_RANK = {CHAT_UNVERIFIED: 0, CHAT_MISSING: 1, CHAT_WEAK: 2, CHAT_VERIFIED: 3}


def today_str():

    return time.strftime("%Y-%m-%d")


def day_of(rec):








    if not isinstance(rec, dict):
        return ""
    for k in ("delivered_at", "deliver_at", "attempt_at"):
        v = str(rec.get(k) or "")
        if len(v) >= 10 and v[4] == "-" and v[7] == "-":
            return v[:10]
    return ""


def derive_chat_state(rec):






    if not isinstance(rec, dict):
        return CHAT_UNVERIFIED
    cands = []
    st = str(rec.get("chat_state") or "")
    if st in CHAT_STATES:
        cands.append(st)
    if rec.get("chat_verified") is True:
        cands.append(CHAT_VERIFIED)
    ev = str(rec.get("chat_evidence") or "")
    if ev == "strong":
        cands.append(CHAT_VERIFIED)
    elif ev == "weak":
        cands.append(CHAT_WEAK)
    if rec.get("chat_verified") is False and rec.get("chat_evidence_at"):
        cands.append(CHAT_MISSING)
    if not cands:
        return CHAT_UNVERIFIED
    return max(cands, key=lambda s: _STATE_RANK.get(s, 0))

_SUCCESS_WORDS = ("投递成功", "已发送招呼", "success", "delivered")


def _load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return default


def _resolve(work_dir=None, name=""):
    wd = work_dir or WORK_DIR
    return os.path.join(wd, name)


def _norm_status(deliver_status, deliver_detail="", decision=""):

    ds = (deliver_status or "").strip().lower()
    detail = deliver_detail or ""
    if ds in ("success", "delivered", "ok"):
        return "success"
    if ds in ("fail", "failed", "error"):
        return "failed"
    if ds in ("skip", "skipped", "already", "dup", "duplicate"):

        if "规则排除" in detail or decision == "REJECT":
            return "rejected"
        return "skipped"
    if any(w in detail for w in _SUCCESS_WORDS[:2]):
        return "success"
    if decision == "REJECT":
        return "rejected"
    if ds:
        return ds
    return "unknown"


def _merge_record(store, job_id, status, payload):

    if not job_id:
        job_id = f"_anon_{len(store)}"
    cur = store.get(job_id)
    if cur is None:
        store[job_id] = payload
        return
    if _STATUS_RANK.get(status, 0) > _STATUS_RANK.get(cur.get("status", "unknown"), 0):
        merged = dict(cur)
        merged.update({k: v for k, v in payload.items() if v not in (None, "", 0)})
        store[job_id] = merged
    else:
        for k, v in payload.items():
            if not cur.get(k) and v:
                cur[k] = v


def _load_chat_marks(work_dir=None):





    prev = _load_json(_resolve(work_dir, UNIFIED_FILE), {}) or {}
    if not isinstance(prev, dict):
        return {}
    marks = {}
    for key in ("delivered", "failed", "rejected"):
        rows = prev.get(key) or []
        if not isinstance(rows, list):
            continue
        for rec in rows:
            if not isinstance(rec, dict):
                continue
            jid = rec.get("jobId") or rec.get("job_id")
            if not jid:
                continue
            keep = {f: rec[f] for f in _CHAT_KEEP_FIELDS if f in rec}
            if keep:
                marks.setdefault(jid, {}).update(keep)
    return marks


def compute(work_dir=None, surface_patch=True):










    serial = _load_json(_resolve(work_dir, SERIAL_FILE), {}) or {}
    stream = _load_json(_resolve(work_dir, STREAM_FILE), {}) or {}
    surface = _load_json(_resolve(work_dir, SURFACE_FILE), []) or []


    surf_by_id = {}
    if surface_patch:
        for j in surface:
            jid = j.get("jobId")
            if jid:
                surf_by_id[jid] = j

    store = {}
    conflicts = 0


    raw_stream = 0
    for j in stream.get("delivered", []) or []:
        raw_stream += 1
        jid = j.get("jobId") or ""
        status = "success"
        rec = {
            "jobId": jid,
            "title": j.get("title", ""),
            "company": j.get("company", ""),
            "salary": j.get("salary", ""),
            "industry": j.get("industry", ""),
            "status": status,
            "detail": j.get("result", "success"),
            "source": "stream",
            "delivered_at": j.get("delivered_at", ""),
        }
        _merge_record(store, jid, status, rec)

    for j in stream.get("failed", []) or []:
        raw_stream += 1
        jid = j.get("jobId") or ""
        rec = {
            "jobId": jid,
            "title": j.get("title", ""),
            "company": j.get("company", ""),
            "salary": j.get("salary", ""),
            "industry": j.get("industry", ""),
            "status": "failed",
            "detail": j.get("reason", ""),
            "source": "stream",
        }
        _merge_record(store, jid, "failed", rec)


    raw_serial = 0
    session_ids = set()
    for r in serial.get("results", []) or []:
        raw_serial += 1
        jid = r.get("jobId") or ""
        status = _norm_status(r.get("deliver_status"), r.get("deliver_detail", ""), r.get("decision", ""))
        rec = {
            "jobId": jid,
            "title": r.get("title", ""),


            "company": r.get("company", "") or "",
            "salary": r.get("salary", "") or "",
            "industry": r.get("industry", "") or "",
            "status": status,
            "detail": r.get("deliver_detail", "") or r.get("reason", ""),
            "decision": r.get("decision", ""),
            "index": r.get("index"),
            "page_order": r.get("page_order"),
            "reason": r.get("reason", ""),
            "source": "serial",
            "delivered_at": r.get("delivered_at", ""),



            "evidence_pending": bool(r.get("evidence_pending")),
        }


        for _ek in _EVIDENCE_KEEP_FIELDS:
            _ev = r.get(_ek)
            if _ev not in (None, ""):
                rec[_ek] = _ev





        for _ck in ("chat_state", "chat_verified", "chat_evidence",
                    "chat_evidence_at", "chat_verified_at"):
            _cv = r.get(_ck)
            if _cv is not None and _cv != "":
                rec[_ck] = _cv
        if jid in store:
            if store[jid].get("status") != status:
                conflicts += 1
            store[jid]["source"] = "serial+stream"
        _merge_record(store, jid, status, rec)
        session_ids.add(jid)


    for jid, rec in store.items():
        s = surf_by_id.get(jid)
        if not s:
            continue
        for k in ("company", "salary", "industry"):
            if not rec.get(k):
                rec[k] = s.get(k, "")




    chat_marks = _load_chat_marks(work_dir)
    if chat_marks:
        for jid, rec in store.items():
            marks = chat_marks.get(jid)
            if marks:
                rec.update(marks)

    def _bucket(records):
        out = {"success": [], "failed": [], "skipped": [], "rejected": [], "unknown": []}
        for rec in records:
            out.setdefault(rec.get("status", "unknown"), []).append(rec)
        return out


    for _rec in store.values():
        if _rec.get("status") == "success":
            _st = derive_chat_state(_rec)
            _rec["chat_state"] = _st
            if _st in (CHAT_VERIFIED, CHAT_WEAK):
                _rec["chat_evidence"] = _STATE_TO_EVIDENCE[_st]
            else:
                _rec["chat_evidence"] = str(_rec.get("chat_evidence") or "none")
            _rec["delivered_day"] = day_of(_rec)

    all_records = list(store.values())
    cum = _bucket(all_records)
    ses = _bucket([r for r in all_records if r.get("jobId") in session_ids])

    def _counts(b):
        return {
            "success": len(b["success"]),
            "failed": len(b["failed"]),
            "skipped": len(b["skipped"]),
            "rejected": len(b["rejected"]),
            "unknown": len(b["unknown"]),
            "total": sum(len(v) for v in b.values()),
        }









    ev_dist = {"strong": 0, "weak": 0, "none": 0}
    for _r in cum["success"]:
        _lvl = str(_r.get("chat_evidence") or "none")
        ev_dist[_lvl if _lvl in ev_dist else "none"] += 1




    _today = today_str()
    _today_ok = [r for r in cum["success"] if r.get("delivered_day") == _today]
    _undated = [r for r in cum["success"] if not r.get("delivered_day")]











    _today_unrefreshed = [r for r in _today_ok if derive_chat_state(r) == CHAT_MISSING]
    _cum_unrefreshed = [r for r in cum["success"] if derive_chat_state(r) == CHAT_MISSING]
    today = {
        "date": _today,
        "success": len(_today_ok),
        "success_effective": len(_today_ok),
        "ghost": 0,
        "unrefreshed": len(_today_unrefreshed),
        "failed": len([r for r in cum["failed"] if day_of(r) == _today]),
        "undated_success": len(_undated),
    }


    chat_dist = {k: 0 for k in CHAT_STATES}
    for _r in cum["success"]:
        chat_dist[derive_chat_state(_r)] += 1






    _pending = [r for r in cum["success"] if r.get("evidence_pending")]



    _pending_open = [r for r in _pending
                     if derive_chat_state(r) not in (CHAT_VERIFIED, CHAT_MISSING)]
    evidence_pending = {
        "pending_success": len(_pending),
        "pending_open": len(_pending_open),
        "today_open": len([r for r in _pending_open if r.get("delivered_day") == _today]),
    }

    return {
        "cumulative": _counts(cum),
        "session": _counts(ses),
        "session_available": bool(serial.get("results")),
        "delivered": sorted(cum["success"], key=lambda r: r.get("index") or 0),
        "failed": cum["failed"],
        "rejected": cum["rejected"],
        "evidence_dist": ev_dist,
        "evidence_dist_total": len(cum["success"]),
        "today": today,
        "ghost_total": 0,
        "unrefreshed_total": len(_cum_unrefreshed),
        "chat_dist": chat_dist,
        "evidence_pending": evidence_pending,
        "sources": {
            "stream_raw": raw_stream,
            "serial_raw": raw_serial,
            "dedup_total": len(all_records),
            "stream_only": len([r for r in all_records if r.get("source") == "stream"]),
        },
        "conflicts": conflicts,
    }


def summary_line(stats):

    c = stats["cumulative"]
    s = stats["session"]
    base = f"累计投递成功 {c['success']} 份 / 失败 {c['failed']} 份"
    if stats.get("session_available"):
        base += f"（本次会话成功 {s['success']}、排除 {s['rejected']}）"
    return base


def save_unified(stats, work_dir=None):
    path = _resolve(work_dir, UNIFIED_FILE)
    payload = dict(stats)

    payload.pop("delivered", None)
    payload.pop("failed", None)
    payload.pop("rejected", None)
    payload["delivered"] = stats.get("delivered", [])
    payload["failed"] = stats.get("failed", [])
    payload["rejected"] = stats.get("rejected", [])
    try:
        atomic_dump_json(path, payload, indent=2)
    except Exception:
        return None
    return path


def report_payload(work_dir=None):

    stats = compute(work_dir)
    return stats["delivered"], stats["failed"], stats


if __name__ == "__main__":
    import sys
    wd = sys.argv[1] if len(sys.argv) > 1 else None
    st = compute(wd)
    print(summary_line(st))
    print(json.dumps({k: v for k, v in st.items() if k not in ("delivered", "failed", "rejected")},
                     ensure_ascii=False, indent=2))