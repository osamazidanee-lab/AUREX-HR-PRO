import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
pytest.importorskip("PySide6")
from zkdesk import i18n


def test_default_ar_and_passthrough_unknown():
    assert i18n.T("نص غير مُترجم بعد") == "نص غير مُترجم بعد"


def test_en_translation(monkeypatch):
    assert i18n.T("الموظفون", lang="en") == "Employees"
    assert i18n.T("الموظفون", lang="ar") == "الموظفون"


def test_set_and_get_lang(tmp_path, monkeypatch):
    monkeypatch.setattr(i18n, "_PATH", str(tmp_path / "lang.txt"))
    assert i18n.get_lang() == "ar"
    i18n.set_lang("en")
    assert i18n.get_lang() == "en"
    i18n.set_lang("xx")
    assert i18n.get_lang() == "ar"


def test_shared_button_helper_translates(tmp_path, monkeypatch):
    """زر btn() المشتركة تُستعمل بعشرات الحوارات - التأكد إنها تترجم فعلاً يغطّي كل تلك الأزرار دفعة وحدة."""
    monkeypatch.setattr(i18n, "_PATH", str(tmp_path / "lang.txt"))
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import pages
    QApplication.instance() or QApplication([])
    b = pages.btn("حذف", lambda: None)
    assert b.text() == "حذف"
    i18n.set_lang("en")
    try:
        b2 = pages.btn("حذف", lambda: None)
        assert b2.text() == "Delete"
    finally:
        i18n.set_lang("ar")
