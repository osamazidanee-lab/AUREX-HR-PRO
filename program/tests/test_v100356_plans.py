"""100.35.6: خطط التفعيل داخل كود التفعيل (متوافقة مع الأكواد القديمة) وعرضها في البرنامج."""
from datetime import date, timedelta
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from zkapp import licformat as lf
from zkdesk.licensing import Licensing

MID = "A1B2-C3D4-E5F6"


def test_plan_roundtrip_and_old_codes():
    k = Ed25519PrivateKey.generate(); pub = k.public_key()
    for plan in ("trial", "annual", "perm", "custom"):
        exp = None if plan == "perm" else date.today() + timedelta(days=20)
        i = lf.parse_activation(lf.make_activation(k, MID, exp, ["hr", "reports"], 5, 1, "شركة", plan=plan), pub, MID)
        assert i["plan"] == plan and i["features"] == {"hr", "reports"} and i["max_emp"] == 5
    old = lf.make_activation(k, MID, date.today() + timedelta(days=9), ["hr"])
    assert lf.parse_activation(old, pub, MID)["plan"] is None


def test_plan_text():
    lc = Licensing(db=None, path="/nonexistent")
    assert lc.plan_text() == ("", None)
    lc.info = {"plan": "trial", "exp": date.today() + timedelta(days=7)}
    assert lc.plan_text() == ("تجريبي", 7)
    lc.info = {"plan": None, "exp": None}
    assert lc.plan_text() == ("دائم", None)
    lc.info = {"plan": "annual", "exp": date.today() + timedelta(days=365)}
    assert lc.plan_text()[0] == "سنوي"
