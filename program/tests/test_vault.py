"""اختبار وحدة التذكّر (vault): يجب أن تكون آمنة افتراضياً على أي نظام غير ويندوز (أو عند فشل DPAPI)،
أي أنها لا تحفظ شيئاً ولا تتظاهر بالنجاح، وتُرجع None عند عدم وجود قيمة محفوظة."""
from zkdesk import vault


def test_remember_recall_roundtrip_or_safely_unsupported(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    if vault.supported():
        assert vault.remember("unit_test_secret", "hello") is True
        assert vault.recall("unit_test_secret") == "hello"
        vault.forget("unit_test_secret")
        assert vault.recall("unit_test_secret") is None
    else:
        assert vault.remember("unit_test_secret", "hello") is False
        assert vault.recall("unit_test_secret") is None


def test_recall_missing_returns_none(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    assert vault.recall("never_saved_before") is None


def test_remember_empty_text_does_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    assert vault.remember("x", "") is False
    assert vault.recall("x") is None
