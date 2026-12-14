"""تسجيل الجوال دون اتصال، وعلامة الجوال بالبرنامج."""
from datetime import datetime, timedelta
import pytest
from test_mobile import mk
from zkdesk import mobile, repo as repo_mod


def emp(repo):
    return repo.add_employee(code="7", name_ar="سارة")


def same_day_or_skip(minutes):
    """الاختبار يسجّل بصمات قبل ساعتين: بعد منتصف الليل مباشرة تقع في يوم أمس فيفقد الاختبار معناه."""
    if (datetime.now() - timedelta(minutes=minutes)).date() != datetime.now().date():
        pytest.skip("يُشغَّل بعد الساعة 02:00 (البصمات المصطنعة تقع في اليوم السابق)")


def stamp(minutes_ago):
    return (datetime.now() - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%d %H:%M:%S")


def test_offline_punch_is_recorded_once_with_phone_time():
    same_day_or_skip(31)
    repo = mk(); eid = emp(repo)
    t = stamp(30)
    r = mobile.do_checkin(repo, eid, {"t": t})
    assert r["offline"] and r["time"] == t[11:16]
    mobile.do_checkin(repo, eid, {"t": t})                       # إعادة إرسال بعد انقطاع: لا تكرار
    rows = [p for p in repo.punches(t[:10] + " 00:00:00", t[:10] + " 23:59:59") if p["code"] == "7"]
    assert len(rows) == 1 and rows[0]["source"] == "mobile-offline" and rows[0]["ts"][:19] == t


def test_offline_time_limits():
    repo = mk(); eid = emp(repo)
    future = (datetime.now() + timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M:%S")
    old = (datetime.now() - timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S")
    for bad in (future, old, "garbage", 5):
        with pytest.raises(mobile.ApiError):
            mobile.do_checkin(repo, eid, {"t": bad})
    assert mobile.do_checkin(repo, eid, {})["time"]               # بلا t: وقت الكمبيوتر كالمعتاد


def test_events_timeline_and_mobile_label():
    same_day_or_skip(121)
    repo = mk(); eid = emp(repo)
    mobile.do_checkin(repo, eid, {"t": stamp(120)})
    mobile.do_checkin(repo, eid, {"t": stamp(5)})
    ev = mobile.emp_day(repo, repo.employee(eid))["events"]
    assert [e["k"] for e in ev] == ["in", "out"] and all(e["off"] for e in ev)
    assert repo_mod.mobile_label("mobile") == "📱 جوال"
    assert "دون اتصال" in repo_mod.mobile_label("mobile-offline")
    assert repo_mod.mobile_label("sync") == "" and repo_mod.mobile_label(None) == ""


def test_punch_log_marks_mobile():
    repo = mk(); eid = emp(repo)
    mobile.do_checkin(repo, eid, {})
    day = datetime.now().strftime("%Y-%m-%d")
    log = repo.punch_log(day + " 00:00:00", day + " 23:59:59")
    assert log and log[0]["device"].startswith("📱") and log[0]["source"] == "mobile"


def test_one_in_and_one_out_per_day():
    same_day_or_skip(121)
    repo = mk(); eid = emp(repo)
    mobile.do_checkin(repo, eid, {"t": stamp(120)})
    with pytest.raises(mobile.ApiError):                          # الخروج خلال أقل من دقيقة
        mobile.do_checkin(repo, eid, {"t": stamp(119.5)})
    out = stamp(10)                                               # نفس الوقت بالثانية: stamp() مرتين قد تعبر حدّ ثانية على جهاز بطيء
    mobile.do_checkin(repo, eid, {"t": out})
    mobile.do_checkin(repo, eid, {"t": out})                      # إعادة إرسال نفس التسجيل: مقبولة بلا تكرار
    with pytest.raises(mobile.ApiError) as x:
        mobile.do_checkin(repo, eid, {})
    assert x.value.status == 409
