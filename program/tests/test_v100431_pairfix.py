"""100.43.1 — «الكمبيوتر وافق بس الجوال ما انربط»:
(1) نتيجة الموافقة بتنسلّم أكتر من مرة لحتى تخلص مهلة التسليم (لو ضاع الرد الأول)، والطلب ما بيرجع يطلع بقائمة الانتظار؛
(2) ساعة الجوال الغلط ما عادت ترفض كل طلب بعد الربط (منتعلّم فرق الساعة بأول طلب موقّع صح)؛
(3) منفذ خادم الجوال حصري على ويندوز (برنامجين ما بيفتحوا نفس المنفذ)."""
import json, os, time
import pytest
from zkdesk import mobile
from test_mobile import mk, call


def _req(st, ip="192.168.1.5"):
    code = st.new_code()
    return json.loads(mobile.handle(st, "POST", "/api/v1/pair", json.dumps({"code": code, "vcode": st.vcode, "name": "جوالي", "dev": "abc", "cert": mobile.CERT_APP_SHA256}).encode(), {}, ip)[2])


def _poll(st, out, ip="192.168.1.5"):
    return json.loads(mobile.handle(st, "POST", "/api/v1/pair/status", json.dumps(out).encode(), {}, ip)[2])


def test_approved_result_is_redelivered_until_delivery_window_ends():
    st = mobile.State(mk()); out = _req(st)
    assert _poll(st, out)["status"] == "pending"
    assert st.decide(out["pair_id"], True)
    a, b = _poll(st, out), _poll(st, out)                       # الرد الأول ضاع بالطريق — التاني لازم يوصل نفس الشي
    assert a["status"] == b["status"] == "approved" and a["device_id"] == b["device_id"] and a["secret"] == b["secret"]
    assert st.pending_list() == []                               # ما بيرجع يطلع «بانتظار الموافقة»
    assert len([d for d in st.devices().values() if d.get("active")]) == 1      # جهاز واحد بس، مش اتنين
    with pytest.raises(mobile.ApiError):                         # رمز انتظار غلط ما بيستلم السر
        _poll(st, {"pair_id": out["pair_id"], "poll": "غلط"})
    st.now = lambda: time.time() + mobile.DELIVER_TTL + 5
    with pytest.raises(mobile.ApiError):                         # بعد مهلة التسليم بينمسح
        _poll(st, out)


def test_approval_near_deadline_still_delivers():
    st = mobile.State(mk()); out = _req(st); t0 = time.time()
    st.now = lambda: t0 + mobile.PAIR_TTL - 2                    # المدير وافق قبل آخر المهلة بثانيتين
    assert st.decide(out["pair_id"], True)
    st.now = lambda: t0 + mobile.PAIR_TTL + 3                    # الجوال سأل بعد ما خلصت مهلة الطلب الأصلية
    st.pending_list()                                            # شاشة الموافقة بتحدّث كل ثانية — ما لازم تمسح الموافقة
    assert _poll(st, out)["status"] == "approved"


def test_rejected_result_redelivered():
    st = mobile.State(mk()); out = _req(st)
    assert st.decide(out["pair_id"], False)
    assert _poll(st, out)["status"] == _poll(st, out)["status"] == "rejected"
    assert st.pending_list() == []


@pytest.mark.parametrize("skew", [-3600, 600, 3 * 3600])
def test_phone_with_wrong_clock_works_after_pairing(skew):
    st = mobile.State(mk()); out = _req(st); st.decide(out["pair_id"], True); r = _poll(st, out)
    did, sec = r["device_id"], r["secret"]
    for _ in range(3):                                           # كل الطلبات بساعة الجوال الغلط بتمشي
        assert call(st, did, sec, "GET", "/api/v1/now", ts=time.time() + skew)[0] == 200
    assert st.devices()[did]["clk"] == pytest.approx(-skew, abs=3)
    assert not st.blocked                                        # ولا حظر للعنوان
    assert call(st, did, sec, "GET", "/api/v1/now")[0] == 200    # الساعة انضبطت — بيمشي وبينمسح الفرق
    assert "clk" not in st.devices()[did]


def test_clock_learning_does_not_weaken_established_device():
    st = mobile.State(mk()); out = _req(st); st.decide(out["pair_id"], True); r = _poll(st, out)
    did, sec = r["device_id"], r["secret"]
    assert call(st, did, sec, "GET", "/api/v1/now")[0] == 200    # جهاز شغّال وساعته مضبوطة
    with pytest.raises(mobile.ApiError) as e:                    # طلب قديم (إعادة إرسال) لسا بينرفض
        call(st, did, sec, "GET", "/api/v1/now", ts=time.time() - 1000)
    assert e.value.status == 401
    with pytest.raises(mobile.ApiError):                         # توقيع غلط ما بيعلّم أي فرق ساعة
        call(st, did, "غلط", "GET", "/api/v1/now", ts=time.time() + 600)
    assert "clk" not in st.devices()[did]
    st2 = mobile.State(mk()); out = _req(st2); st2.decide(out["pair_id"], True); r = _poll(st2, out)
    with pytest.raises(mobile.ApiError):                         # فرق أكبر من أسبوع ما بينقبل
        call(st2, r["device_id"], r["secret"], "GET", "/api/v1/now", ts=time.time() - mobile.CLOCK_MAX - 100)


def test_learned_offset_keeps_replay_protection():
    st = mobile.State(mk()); out = _req(st); st.decide(out["pair_id"], True); r = _poll(st, out)
    did, sec = r["device_id"], r["secret"]; ts = time.time() + 7200
    call(st, did, sec, "GET", "/api/v1/now", ts=ts, nonce="a" * 16)
    with pytest.raises(mobile.ApiError):                         # نفس الطلب مرة تانية
        call(st, did, sec, "GET", "/api/v1/now", ts=ts, nonce="a" * 16)
    with pytest.raises(mobile.ApiError):                         # طلب أقدم من نافذة SKEW حسب ساعة الجوال
        call(st, did, sec, "GET", "/api/v1/now", ts=ts - 1000)


def test_server_port_is_exclusive_on_windows():
    assert mobile._Srv.allow_reuse_address == (os.name != "nt")
    assert "server_bind" in mobile._Srv.__dict__


def test_release_notes_and_installer_version():
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    notes = open(os.path.join(root, "RELEASE_NOTES.txt"), encoding="utf-8").read()
    if notes.startswith("إصدار 100.43.1"):                                   # 100.50.1: الملاحظات للإصدار الحالي بس
        assert "ربط جوال المدير" in notes
        assert '#define AppVer "100.43.1"' in open(os.path.join(root, "installer_desktop.iss"), encoding="utf-8").read()
