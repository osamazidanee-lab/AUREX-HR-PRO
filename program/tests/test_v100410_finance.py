"""100.41.0 — مركز الإعدادات: المجموعات الأربع، «النظام المالي» (نفس مفاتيح البرنامج)، و«التقارير» (أعمدة، مجموع، مين بيشوف، إرسال PDF)."""
import json
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from datetime import date, datetime

import pytest

from test_v100350 import _close, _repo, _win


# ---------------------------------------------------------------- finrules (بدون واجهة)
def test_finance_snapshot_reads_and_writes_existing_keys():
    from zkdesk import finrules, otreq
    r = _repo()
    r.set_setting("currency_symbol", "JD"); r.set_setting("bank_currency", "JOD"); r.set_ins_tax(7.5, 5)
    s = finrules.snapshot(r)
    assert s["currency_symbol"] == "JD" and s["bank_currency"] == "JOD" and s["ins_pct"] == 7.5 and s["tax_pct"] == 5
    assert s["net_round"] == 0 and not s["late_on"] and not s["ot_approval"] and s["fiscal_start"] == 1
    new = dict(s, ins_pct=8.0, tax_pct=6.0, ot_approval=True, currency_symbol="₪", loan_max_pct=30, approve_limit=500,
               cost_centers="الإدارة\nالمبيعات\nالإدارة", pay_methods="bank,cash,wallet", fiscal_start=4)
    done = finrules.save(r, new, s, "admin")
    # نفس المفاتيح الأصلية — مش نسخ جديدة
    assert r.setting("ins_pct") == "8.0" and r.setting("tax_pct") == "6.0" and r.ins_tax_hist()
    assert otreq.enabled(r) and otreq.history(r) and r.setting("currency_symbol") == "₪"
    assert finrules.cost_centers(r) == ["الإدارة", "المبيعات"] and finrules.pay_methods(r) == ["bank", "cash", "wallet"]
    assert finrules.fiscal_year(r, date(2026, 2, 1)) == (date(2025, 4, 1), date(2026, 3, 31))
    assert {"ins_tax", "ot_approval", "cost_centers"} <= set(done)
    assert any("النظام المالي" in a["what"] for a in r.audit_list(20))
    # بلا تغيير = ولا كتابة
    assert finrules.save(r, finrules.snapshot(r), finrules.snapshot(r)) == []


def test_round_late_helpers_and_limits():
    from zkdesk import finrules
    assert finrules.round_net(1234.567, 0) == 1234.57 and finrules.round_net(1234.567, 1) == 1235 and finrules.round_net(1234.52, 0.05) == 1234.5
    assert finrules.round_net(1234.525, 0.05) == 1234.55
    assert finrules.late_amount(90, 10.0, {"on": 1, "mult": 1.5, "free": 30}) == pytest.approx(60 / 60 * 10 * 1.5)
    assert finrules.late_amount(90, 10.0, {"on": 0}) == 0
    r = _repo()
    assert finrules.user_limit(r, {"role": "hr", "max_amount": 0}) == 0
    r.set_setting("approve_limit", "300")
    assert finrules.user_limit(r, {"role": "hr", "max_amount": 0}) == 300
    assert finrules.user_limit(r, {"role": "hr", "max_amount": 100}) == 100 and finrules.user_limit(r, {"role": "admin"}) == 0
    r.set_setting("loan_max_pct", "25")
    emp = {"salary_type": "monthly", "base_salary": 2000, "allowances": 0}
    assert finrules.loan_check(r, emp, 500) == "" and "أكبر من الحد" in finrules.loan_check(r, emp, 501)


def _late_month(r):
    """موظف شهري تأخّر 3 أيام نص ساعة بشهر 2026-11."""
    r.add_shift("ص", "08:00", "16:00", 10)
    eid = r.add_employee(code="7", name_ar="سامر", salary_type="monthly", base_salary=2600)
    dev = r.save_device(None, "ب", "10.0.0.1")
    rows = []
    for d in range(1, 31):
        day = date(2026, 11, d)
        if day.weekday() in (4, 5):
            continue
        first = "08:30" if d in (2, 3, 4) else "08:00"
        rows += [("7", "%s %s:00" % (day.isoformat(), first), 0, 0), ("7", "%s 16:00:00" % day.isoformat(), 0, 0)]
    r.add_punches(dev, rows)
    return eid


def test_payroll_late_deduction_and_rounding_by_month():
    from zkdesk import attendance as A, finrules
    r = _repo(); eid = _late_month(r)
    base = A.month_all(r, "2026-11", eid)[0]
    assert base["s"]["late_min"] == 90 and base["pay"]["late_ded"] == 0 and base["pay"]["round_diff"] == 0
    # تفعيل اليوم (كانون الأول) ما بيغيّر تشرين الثاني
    finrules.save(r, dict(finrules.snapshot(r), late_on=True, late_mult=1.0, late_free=30, net_round=5.0), finrules.snapshot(r))
    assert A.month_all(r, "2026-11", eid)[0]["pay"]["net"] == base["pay"]["net"]
    assert finrules.late_rule(r, "2026-12")["on"] and finrules.round_step(r, "2026-12") == 5.0
    # نفس القاعدة من تشرين الثاني
    finrules._hist_set(r, "late_rule_hist", {"on": 1, "mult": 1.0, "free": 30}, today=date(2026, 11, 1))
    finrules._hist_set(r, "net_round_hist", 5.0, today=date(2026, 11, 1))
    x = A.month_all(r, "2026-11", eid)[0]; p = x["pay"]
    wd = x["s"]["work_days"]
    assert p["late_ded"] == pytest.approx(round(60 / 60 * 2600 / wd / 8, 2), abs=0.01)
    assert p["net"] % 5 == 0 and p["net"] == pytest.approx(base["pay"]["net"] - p["late_ded"] + p["round_diff"], abs=0.01)
    from zkdesk.gui.pages import _slip_rows
    names = [k for k, _v in _slip_rows(x)]
    assert any("خصم التأخير" in k for k in names) and ("تقريب الصافي" in names) == bool(p["round_diff"])
    # الموظف اللي «خصم التأخير من الراتب» مطفي عنده ما بيتخصم
    r.update_employee(eid, late_deduct=0)
    assert A.month_all(r, "2026-11", eid)[0]["pay"]["late_ded"] == 0


def test_closed_month_keeps_old_rule():
    from zkdesk import finrules
    r = _repo()
    m = date.today().strftime("%Y-%m")
    r.payroll_set_state(m, "closed", "admin")
    finrules.save(r, dict(finrules.snapshot(r), net_round=1.0), finrules.snapshot(r))
    assert finrules.round_step(r, m) == 0 and finrules.round_step(r, "2999-01") == 1.0


# ---------------------------------------------------------------- replayout
def test_report_layout_apply_columns_widths_totals():
    from zkdesk import replayout
    r = _repo()
    h = ["الموظف", "المبلغ", "القسط", "أول شهر", "المسدّد", "المتبقي", "الحالة", "ملاحظة"]
    rows = [["أ", "100.00", "10.00", "2026-01", "50.00", "50.00", "جارية", ""], ["ب", "200.00", "20.00", "2026-02", "0.00", "200.00", "جارية", "x"]]
    h2, rows2, w = replayout.apply(r, "loans", h, rows)
    assert h2 == h and rows2 == rows                 # بلا إعداد = زي ما هو
    lay = replayout.layout(r, "loans")
    lay["cols"] = [["المتبقي", 1, "w"], ["الموظف", 1, "n"], ["ملاحظة", 0, "n"]] + [c for c in lay["cols"] if c[0] not in ("المتبقي", "الموظف", "ملاحظة")]
    lay["total"] = True
    replayout.save_layouts(r, {"loans": lay}, "admin")
    h2, rows2, w = replayout.apply(r, "loans", h, rows)
    assert h2[:2] == ["المتبقي", "الموظف"] and "ملاحظة" not in h2 and len(w) == len(h2) and w[0] > w[1]
    assert rows2[-1][0] == "250.00" and "الإجمالي" in rows2[-1]
    # كشف الرواتب: سطر المجموع الموجود بينشال لما يكون مطفي
    ph = list(replayout.BY_KEY["payroll"][6]); row = ["1", "أ", "شهري"] + [1.0] * 14
    tot = ["", "الإجمالي"] + [""] * 14 + [1.0]
    assert replayout.apply(r, "payroll", ph, [row, tot])[1][-1][1] == "الإجمالي"
    replayout.save_layouts(r, {"payroll": dict(replayout.layout(r, "payroll"), total=False)})
    assert len(replayout.apply(r, "payroll", ph, [row, tot])[1]) == 1
    assert replayout.key_for("payroll_2026-11") == "payroll" and replayout.key_for("", "السلف والقروض") == "loans"
    # payroll_html: أسماء الأعمدة البديلة
    names = ["الموظف", "الرقم", "إضافي (س)", "قسط سلفة", "الصافي"]
    replayout.save_layouts(r, {"payroll": {"cols": [["قسط السلفة", 0, "n"]] + [[c, 1, "n"] for c in ph if c != "قسط السلفة"]}})
    assert 3 not in replayout.apply_cols(r, "payroll", names)


def test_report_roles_and_section_visibility():
    from zkdesk import replayout
    r = _repo()
    acc = {"role": "accountant", "perms": "payroll"}; hr = {"role": "hr", "perms": "x"}; scoped = {"role": "custom", "dept_scope": "3"}
    assert replayout.allowed(r, "payroll", hr) and replayout.section_ok(r, "payroll", hr)
    replayout.save_layouts(r, {"payroll": dict(replayout.layout(r, "payroll"), roles=["accountant", replayout.ROLE_SCOPED])})
    assert replayout.allowed(r, "payroll", acc) and not replayout.allowed(r, "payroll", hr) and replayout.allowed(r, "payroll", scoped)
    assert not replayout.section_ok(r, "payroll", hr) and replayout.allowed(r, "payroll", {"role": "admin"})
    # تقرير الموظفين: بيمنع التصدير بس، ما بيخفي صفحة الموظفين
    replayout.save_layouts(r, {"employees": dict(replayout.layout(r, "employees"), roles=["accountant"])})
    assert not replayout.allowed(r, "employees", hr) and replayout.section_ok(r, "employees", hr)


def test_schedule_due_and_pdf_sent_with_chosen_columns():
    from zkdesk import replayout, tgreport
    r = _repo(); r.add_employee(code="1", name_ar="أحمد")
    r.set_secret("tg_token", "T") if hasattr(r, "set_secret") else r.set_setting("tg_token", "T")
    r.set_setting("tg_chat", "42")
    replayout.save_schedules(r, {"loans": {"on": 1, "freq": "weekly", "time": "09:00", "wday": 2}, "leaves": {"on": 1}})
    assert "leaves" not in replayout.schedules(r)              # تقرير ما بيدعم الإرسال
    wed = datetime(2026, 12, 16, 9, 30)
    assert replayout.due(r, wed) == ["loans"] and replayout.due(r, datetime(2026, 12, 16, 8, 0)) == [] and replayout.due(r, datetime(2026, 12, 17, 10)) == []
    lay = replayout.layout(r, "loans"); lay["cols"][-1][1] = 0
    replayout.save_layouts(r, {"loans": lay})
    got, sent = {}, []

    def render(path, title, h, rows, w):
        got.update(title=title, h=h); open(path, "wb").write(b"%PDF-1.4 test")

    def opener(req):
        sent.append(req); return json.dumps({"ok": True}).encode()
    if not r.secret("tg_token"):
        pytest.skip("no secret store")
    res = replayout.run_due(r, wed, opener, render)
    assert res and res[0][1] and got["h"][-1] != "ملاحظة" and "ملاحظة" not in got["h"]
    req = sent[0]
    assert req.full_url.endswith("/sendDocument") and b"%PDF-1.4 test" in req.data and b'name="chat_id"' in req.data
    assert replayout.due(r, wed) == []                          # انبعت اليوم
    assert not replayout.EMAIL_SUPPORTED


def test_send_doc_reports_telegram_error(tmp_path):
    from zkdesk import tgreport
    p = tmp_path / "a.pdf"; p.write_bytes(b"x")
    with pytest.raises(tgreport.SendError):
        tgreport.send_doc("T", "1", str(p), "c", lambda q: json.dumps({"ok": False, "description": "bad"}).encode())


# ---------------------------------------------------------------- الواجهة
def test_settings_groups_finance_reports_search_and_save():
    from zkdesk.gui import modset, setcenter, setfin
    qa, r, w = _win()
    try:
        b = setcenter.SettingsBody(w, r)
        assert b.nav.count() == len(setcenter.SECTIONS) == b.stack.count()
        heads = [row.head.text() for row in b.rows if row.head is not None]
        assert heads == ["عام", "الشركة والتقارير", "البرنامج"]
        groups = {setcenter.group_of(k) for k in b.keys}
        assert groups == {"عام", "الشركة والتقارير", "البرنامج"}
        # 100.53.0: الإعدادات العامة للبرنامج بس — إعدادات الرواتب صارت جوّا «الرواتب» (مكان واحد بلا تكرار)
        assert b.keys == ["overview", "customize", "home", "appearance", "region", "alerts", "company", "print", "reports", "prefs", "about"]
        assert "finance" not in b.keys and not setcenter.LINKS
        pb = modset.ModuleSettingsBody(w, r, "payroll")
        assert pb.keys == ["finance"] and pb.side.isHidden()
        # البحث بيلاقي حقول الرواتب جوّا إعداداتها، وحقول التقارير بالإعدادات العامة
        pb.q.setText("الضمان الاجتماعي"); qa.processEvents()
        assert not pb.nav.item(0).isHidden() and pb.keys[pb.nav.currentRow()] == "finance"
        pb.q.setText(""); qa.processEvents()
        b.q.setText("دقائق التأخير"); qa.processEvents()
        assert not b.nav.item(b.keys.index("reports")).isHidden()
        vis = [it.key for it in b.rep.items.values() if not it.isHidden()]
        assert "attendance" in vis and "loans" not in vis
        b.q.setText(""); qa.processEvents()
        # تعديل مالي ← شريط الحفظ ← حفظ بنفس المفاتيح
        pb.nav.setCurrentRow(0); f = pb.fin
        assert pb.h_title.text() == "إعدادات الرواتب"
        f.ins.setValue(7.0); f.late_on.setChecked(True)
        assert pb.pending() and pb.bar.isVisibleTo(pb)
        pb._save()
        assert r.setting("ins_pct") == "7.0" and not pb.pending()
        from zkdesk import finrules
        assert finrules.late_rule(r, finrules._first_open(r))["on"]
        # التقارير: إخفاء عمود + سطر مجموع + دور
        rep = b.rep; rep.pick("loans")
        rep.t.cellWidget(7, 1).findChild(setfin.Switch).setChecked(False)
        rep.total.setChecked(True); rep.roles.btns["accountant"].setChecked(True)
        assert b.pending()
        b._save()
        from zkdesk import replayout
        lay = replayout.layout(r, "loans")
        assert lay["total"] and lay["roles"] == ["accountant"] and [c for c in lay["cols"] if c[0] == "ملاحظة"][0][1] == 0
        # تراجع عن آخر حفظ
        rep._move(0, 1); assert rep.state["loans"]["cols"][1][0] == "الموظف"
        b._undo(); assert rep.state["loans"]["cols"][0][0] == "الموظف"
    finally:
        _close(w)


def test_finance_read_only_without_payroll_rules():
    from zkdesk.gui import setfin

    class W:
        granted = {"reports"}; user = {"role": "viewer", "username": "v"}
    qa, r, w = _win()
    try:
        f = setfin.make_finance(W(), r, lambda *_: None)
        assert not f.can_edit and not f.ins.isEnabled() and f.save() == []
        rp = setfin.make_reports(W(), r, lambda *_: None)
        assert not rp.can_edit and not rp.total.isEnabled()
    finally:
        _close(w)


@pytest.mark.parametrize("dark", [False, True])
def test_new_sections_render_fit_light_dark(dark):
    from PySide6.QtWidgets import QScrollArea
    from zkdesk.gui import modset, setcenter, theme
    qa, r, w = _win()
    try:
        theme.apply(qa, dark)
        b = setcenter.SettingsBody(w, r); b.resize(1300, 680); b.show(); qa.processEvents()
        pb = modset.ModuleSettingsBody(w, r, "payroll"); pb.resize(1300, 680); pb.show(); qa.processEvents()
        for body, k in ((pb, "finance"), (b, "reports")):
            body.nav.setCurrentRow(body.keys.index(k)); qa.processEvents(); qa.processEvents()
            sa = body.stack.currentWidget()
            assert isinstance(sa, QScrollArea) and sa.horizontalScrollBar().maximum() == 0, k
            img = sa.grab().toImage(); assert not img.isNull() and img.width() > 600
        pb.hide()
        # رؤوس المجموعات ذهبية فوق الكحلي (نفس الشكل بالوضعين)
        assert "#F3D98B" in b.rows[0].head.styleSheet()
        b.hide()
    finally:
        theme.apply(qa, False); _close(w)


def test_export_honours_report_layout_and_denies_role(monkeypatch, tmp_path):
    from zkdesk import replayout
    from zkdesk.gui import pages
    qa, r, w = _win()
    try:
        lay = replayout.layout(r, "leaves"); lay["cols"][0][1] = 0
        replayout.save_layouts(r, {"leaves": lay})
        h = ["الموظف", "النوع", "من", "إلى", "الأيام", "الحالة", "ملاحظة"]
        got = pages.report_layout(None, "الإجازات", h, [["أ", "سنوية", "1", "2", "2", "معتمدة", ""]], "leaves")
        assert got and "الموظف" not in got[0]
        saved = {}
        monkeypatch.setattr(pages.QFileDialog, "getSaveFileName", lambda *a, **k: (str(tmp_path / "x.xlsx"), ""))
        monkeypatch.setattr(pages, "_xlsx", lambda path, headers, rows, title, widths=None: saved.update(h=headers, w=widths))
        monkeypatch.setattr(pages, "say", lambda *a, **k: None)
        pages.export_xlsx(None, "الإجازات", h, [["أ", "سنوية", "1", "2", "2", "معتمدة", ""]], "leaves")
        assert "الموظف" not in saved["h"] and len(saved["w"]) == len(saved["h"])
        replayout.save_layouts(r, {"leaves": dict(lay, roles=["accountant"])})
        replayout.set_user({"role": "hr"})
        assert pages.report_layout(None, "الإجازات", h, [], "leaves") is None
    finally:
        from zkdesk import replayout as rl
        rl.set_user({"role": "admin", "perms": "*"}); _close(w)


def test_annual_slip_follows_fiscal_year(monkeypatch):
    from zkdesk.gui import pages
    r = _repo(); eid = r.add_employee(code="5", name_ar="ر", salary_type="monthly", base_salary=1000)
    r.set_setting("fiscal_start", "4")
    seen = []
    from zkdesk import attendance as A
    monkeypatch.setattr(A, "month_all", lambda repo, month, emp_id=None, **k: seen.append(month) or [])
    pages.annual_slip_html(r, "2025", r.employee(eid))
    assert seen[0] == "2025-04" and "2026-01" in seen and "2025-03" not in seen


def test_new_strings_have_english():
    from zkdesk import i18n
    for s in ("النظام المالي", "التقارير", "عام", "العمل", "الأمان", "النظام", "خصم التأخير", "مجموع آخر الجدول", "من يطّلع على هذا التقرير",
              "PDF على تيليجرام المدير (من «تقارير آلية»). البريد الإلكتروني غير متاح: لا يوجد مرسِل بريد في البرنامج."):
        assert i18n.T(s, "en") != s, s
