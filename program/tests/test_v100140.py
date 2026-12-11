"""100.14.0: الشريط العلوي (Dock)، واجهة الدخول الجديدة، تفضيلات البرنامج، وتصميم التقارير المرتبط بالقسيمة."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication([])
from zkdesk.gui import loginfx, pdf, pages, settingsplus, syscenter


def test_greeting_and_caps():
    assert "صباح" in loginfx.greeting(8) and "مساء" in loginfx.greeting(19)
    assert loginfx.caps_on() in (True, False)


class _Repo:
    def __init__(self):
        self.d = {}
    def setting(self, k, d=""):
        return self.d.get(k, d)


def test_report_options_flow_into_slip():
    r = _Repo(); r.d.update(report_qr="0", report_compare="0", report_sigs="المدير، الموظف", report_slip_note="ملاحظة خاصة", currency_symbol="$")
    old = pages._ACTIVE_REPO; pages._ACTIVE_REPO = r
    try:
        x = settingsplus._sample()[0]
        h = pages.slip_html("2026-11", x, "", {"prev_net": 100.0, "code": "AX-1111-2222", "leave": (14, 3, 11)})
        assert "AX-1111-2222" not in h and "عن الشهر الماضي" not in h and "ملاحظة خاصة" in h and "المدير" in h and "$" in h
        r.d.update(report_qr="1", report_compare="1")
        h = pages.slip_html("2026-11", x, "", {"prev_net": 100.0, "code": "AX-1111-2222"})
        assert "AX-1111-2222" in h and "عن الشهر الماضي" in h
        assert "كشف الرواتب" in pages.payroll_html("2026-11", settingsplus._sample())
    finally:
        pages._ACTIVE_REPO = old; pdf.use_theme(None)


def test_ui_scale_file(tmp_path, monkeypatch):
    monkeypatch.setattr(syscenter, "ui_scale_file", lambda: str(tmp_path / "s.txt"))
    assert syscenter.read_ui_scale() == 100
    assert syscenter.write_ui_scale(125) and syscenter.read_ui_scale() == 125
    (tmp_path / "s.txt").write_text("999"); assert syscenter.read_ui_scale() == 100
