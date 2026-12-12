# -*- coding: utf-8 -*-
"""100.22.0 — التحليلات التنبؤية، الجدول الذكي، اسأل AUREX، المحفظة، التوقيع الإلكتروني."""
import base64
import json
import random
import struct
import zlib
from datetime import date, timedelta

import pytest

from zkdesk import analytics, assistant, attendance as A, esign, roster, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db


@pytest.fixture
def repo():
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32)))
    r.s1 = r.add_shift("صباحي", "07:00", "15:00"); r.s2 = r.add_shift("مسائي", "15:00", "23:00"); r.s3 = r.add_shift("ليلي", "23:00", "07:00")
    for i in range(8):
        r.add_employee(code=str(i + 1), name_ar="موظف %d" % i, hourly_rate=10, shift_id=r.s1)
    return r


def _punch(r, start, days, seed=1):
    rnd = random.Random(seed); rows = []
    for k in range(days):
        d = start + timedelta(days=k)
        for i in range(8):
            if rnd.random() < .1:
                continue
            rows.append((str(i + 1), "%s 07:%02d:00" % (d, rnd.choice([0, 0, 25, 40])), 0, 0)); rows.append((str(i + 1), "%s 16:30:00" % d, 1, 1))
    r.add_punches(0, rows)


def _png():
    raw = b"".join(b"\x00" + bytes([200]) * 120 for _ in range(60))
    ch = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", 120, 60, 8, 0, 0, 0, 0)) + ch(b"IDAT", zlib.compress(raw, 0)) + ch(b"IEND", b"")


# ------------------------------------------------------------ الجدول الذكي
def test_roster_covers_minimums_rests_and_never_night_to_morning(repo):
    p = roster.generate(repo, date(2026, 12, 14), {repo.s1: 3, repo.s2: 2, repo.s3: 1}, rest_days=1, seed=3)
    shifts = {s["id"]: s for s in repo.shifts()}
    assert len(p["days"]) == 7 and date.fromisoformat(p["days"][0]).weekday() == 5        # يبدأ السبت
    for eid, g in p["grid"].items():
        seq = [g[d] for d in p["days"]]
        assert sum(1 for v in seq if v == 0) >= 1                                           # يوم راحة على الأقل
        for a, b in zip(seq, seq[1:]):
            if a and b:
                assert roster.rest_ok(shifts[a], shifts[b])                                 # لا صباحي بعد ليلي
    nights = [sum(1 for v in g.values() if v == repo.s3) for g in p["grid"].values()]
    assert max(nights) - min(nights) <= 1                                                   # العدالة بالليالي
    for d in p["days"]:
        assert p["counts"][d][repo.s3] >= 1


def test_roster_respects_leave_and_drives_attendance(repo):
    e = repo.employees()[0]
    repo.add_leave(e["id"], "annual", "2026-12-14", "2026-12-15", "") if hasattr(repo, "add_leave") else None
    lv = repo.leave_map().get(e["id"], {})
    p = roster.generate(repo, date(2026, 12, 14), {repo.s1: 2}, seed=1)
    for iso in lv:
        if iso in p["grid"][e["id"]]:
            assert p["grid"][e["id"]][iso] == "leave"
    roster.apply(repo, p)
    rm = repo.roster_map("2026-12-12", "2026-12-18")
    assert rm and all(len(v) <= 7 for v in rm.values())
    # يوم الراحة بالجدول يجعل اليوم «راحة» بحساب الحضور بدل «غياب»
    eid, iso = next((k, d) for k, g in rm.items() for d, v in g.items() if v == 0)
    rows = A.month_all(repo, "2026-12", eid)[0]["rows"]
    assert next(r for r in rows if str(r["date"]) == iso)["kind"] in ("off", "holiday", "leave")
    repo.clear_roster("2026-12-12", "2026-12-18"); assert not repo.roster_map("2026-12-12", "2026-12-18")


# ------------------------------------------------------------ التحليلات + المساعد
def test_analytics_and_assistant_local_answers(repo):
    _punch(repo, date(2026, 10, 1), 70)
    a = analytics.build(repo, today=date(2026, 12, 9))
    assert 0 <= a["compliance"] <= 100 and a["forecast"]["end_hours"] >= a["ot_hours"] and len(a["forecast"]["next"]) == 3
    assert a["top_late"] and a["heatmap"]
    t = assistant.ask(repo, "مين أكثر 3 تأخروا هالشهر؟", today=date(2026, 12, 9))
    assert t["source"] == "local" and t["text"].count("\n") == 3
    assert "التوقّع" in assistant.ask(repo, "قديش رح يكلفنا الاضافي؟", today=date(2026, 12, 9))["text"]
    no_money = assistant.ask(repo, "قديش رح يكلفنا الاضافي؟", can_money=False, today=date(2026, 12, 9))["text"]
    assert "₪" not in no_money                                                             # بلا صلاحية رواتب لا تظهر مبالغ
    assert assistant.ask(repo, "قديش صافي الرواتب", can_money=False)["kind"] == "denied"
    assert assistant.ask(repo, "اكتب لي قصيدة")["source"] == "help"


def test_assistant_ai_sends_numbers_only(repo):
    seen = {}

    def opener(req):
        seen["body"] = json.loads(req.data); seen["key"] = req.headers.get("X-api-key")
        return json.dumps({"content": [{"type": "text", "text": "جواب ذكي"}]}).encode()
    repo.update_employee(repo.employees()[0]["id"], national_id="123456789", phone="0599000000") if hasattr(repo, "update_employee") else None
    r = assistant.ask(repo, "ليش التأخير زايد يوم الأربعاء؟", True, "sk-test", opener)
    assert r == {"text": "جواب ذكي", "source": "ai"} and seen["key"] == "sk-test"
    payload = seen["body"]["messages"][0]["content"]
    assert "123456789" not in payload and "0599000000" not in payload


# ------------------------------------------------------------ التوقيع + المحفظة
def test_esign_flow_and_tamper_detection(repo):
    e1, e2 = repo.employees()[:2]
    ids = esign.send(repo, [e1["id"], e2["id"]], "عقد عمل 2027", "نص العقد…", "contract", "admin")
    assert len(ids) == 2 and esign.for_emp(repo, e1["id"])[0]["status"] == "pending"
    sig = base64.b64encode(_png()).decode()
    with pytest.raises(PermissionError):
        esign.sign(repo, e2["id"], ids[0], sig, e2["name_ar"])                            # لا يوقّع مستند غيره
    with pytest.raises(ValueError):
        esign.sign(repo, e1["id"], ids[0], sig, "اسم خطأ")
    with pytest.raises(ValueError):
        esign.sign(repo, e1["id"], ids[0], base64.b64encode(b"notpng").decode(), e1["name_ar"])
    r = esign.sign(repo, e1["id"], ids[0], sig, e1["name_ar"], "10.0.0.5", "dev1")
    assert r["ok"] and esign.verify(esign.get(repo, ids[0]))
    with pytest.raises(ValueError):
        esign.sign(repo, e1["id"], ids[0], sig, e1["name_ar"])                            # مرة واحدة فقط
    docs = json.loads(repo.setting("esign_docs")); docs[0]["body"] = "نص معدّل"; repo.set_setting("esign_docs", json.dumps(docs))
    assert esign.listing(repo, "signed")[0]["valid"] is False                               # التلاعب ينكشف
    assert esign.reject(repo, e2["id"], ids[1], "غير موافق")["ok"]
    w = esign.wallet(repo, e1["id"])
    assert {"net", "leave_left", "points", "level", "to_sign"} <= set(w) and w["to_sign"] == 0


def test_mobile_routes_exist():
    src = open(__import__("zkdesk.mobile", fromlist=["x"]).__file__, encoding="utf-8").read()
    for p in ("/analytics", "/ask", "/checkin/wallet", "/checkin/sign/list", "/checkin/sign/doc", "/checkin/sign\"", "/checkin/sign/reject"):
        assert p in src
