"""قالب مستندات PDF والطباعة: رأس بشعار الشركة (من «بيانات الشركة»)، شريط عنوان، جداول، توقيعات."""
import html as _html
import re
from datetime import datetime
from PySide6.QtCore import QMarginsF, QUrl
from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument

# قوالب التقارير (الإصدار 10.2): ملكي/زمرّدي/أونيكس/كلاسيكي/رسمي + مخصّص بلونين يختارهما الزبون
THEMES = {
    # 10.9.0: الافتراضي الجديد — فاتح بألوان البرنامج (بلا كتل غامقة: طباعة أسرع وحبر أقل)
    "aurex": dict(name="AUREX — أزرق ملكي فاتح", ink="#0B1B3F", rule="#2563EB", band_bg="#EEF4FF", band_fg="#1E3A8A", head_bg="#E8F0FE", head_fg="#0B1B3F", zebra="#F8FAFF", total="#E6EEFC", line="#BFD3F6", soft="#F5F8FF", grey="#475569"),
    "royal": dict(name="ملكي — كحلي وذهبي", ink="#0B1F3A", rule="#B8892B", band_bg="#0B1F3A", band_fg="#E8C77A", head_bg="#0B1F3A", head_fg="#F3DFA6", zebra="#FBF8F1", total="#F3E8CC", line="#D9C9A0", soft="#FBF8F1", grey="#6B7280"),
    "emerald": dict(name="زمرّدي — أخضر وذهبي", ink="#064E3B", rule="#C9A227", band_bg="#064E3B", band_fg="#F2DC8B", head_bg="#065F46", head_fg="#FDF3C8", zebra="#F4FBF7", total="#E3F4EA", line="#B9DCC9", soft="#F4FBF7", grey="#5B6B64"),
    "onyx": dict(name="أونيكس — أسود وفضي", ink="#111827", rule="#9CA3AF", band_bg="#111827", band_fg="#F3F4F6", head_bg="#1F2937", head_fg="#F9FAFB", zebra="#F7F7F8", total="#E5E7EB", line="#D1D5DB", soft="#F7F7F8", grey="#6B7280"),
    "classic": dict(name="كلاسيكي — أزرق فاتح", ink="#1E40AF", rule="#BFD7FF", band_bg="#F0F6FF", band_fg="#1E40AF", head_bg="#E6F0FF", head_fg="#1E40AF", zebra="#FAFCFF", total="#EEF5FF", line="#DCE7F7", soft="#F5F9FF", grey="#64748B"),
    "mono": dict(name="رسمي مبسّط — أبيض وأسود", ink="#111111", rule="#111111", band_bg="#FFFFFF", band_fg="#111111", head_bg="#EEEEEE", head_fg="#111111", zebra="#FAFAFA", total="#E8E8E8", line="#999999", soft="#FFFFFF", grey="#555555"),
}
TH = dict(THEMES["aurex"], font="Cairo", size=10, footer="", logo=True, qr=True, compare=True, infobox=True, sigs=["توقيع الموظف", "المحاسب", "الختم والاعتماد"],
          sigs_payroll=["المحاسب", "المدير المالي", "المدير العام"], slip_note="هذه القسيمة سرية وخاصة بالموظف", currency="₪", cur_name="شيكل", cur_sub="أغورة")
THEMES["aurex"]["name"] = "ألوان البرنامج (ملكي ذهبي أو اللوحة المختارة)"


def app_theme():
    """100.12.0: القسائم والتقارير بنفس ألوان البرنامج — كحلي ملكي وذهبي افتراضياً، أو لوحة الزبون المختارة."""
    try:
        from . import theme
        c0, c1, c2 = theme.PAL[:3]
    except Exception:
        c0, c1, c2 = ("#0F172A", "#1E3A8A", "#B45309")
    return dict(name=THEMES["aurex"]["name"], ink=c0, rule=_mix(c2, "#FFFFFF", 0.1), band_bg=_mix(c1, "#FFFFFF", 0.95), band_fg=c1, head_bg=_mix(c1, "#FFFFFF", 0.9),
                head_fg=c0, zebra=_mix(c1, "#FFFFFF", 0.975), total=_mix(c2, "#FFFFFF", 0.86), line=_mix(c1, "#FFFFFF", 0.78), soft=_mix(c1, "#FFFFFF", 0.96), grey="#475569")


def _mix(c, w, t):
    """يمزج لوناً مع الأبيض بنسبة t (0..1) لاشتقاق ألوان الخلفيات الفاتحة من لون الزبون."""
    c = c.lstrip("#"); r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4)); W = int(w.lstrip("#")[:2], 16)
    return "#%02X%02X%02X" % tuple(int(x + (W - x) * t) for x in (r, g, b))


def _refresh():
    try:
        from . import pages
        use_theme(pages._ACTIVE_REPO)
    except Exception:
        pass


def use_theme(repo=None):
    """يقرأ إعدادات تصميم التقارير من الإعدادات العامة ويطبّقها على كل مستند يُولَّد بعدها."""
    key = (repo.setting("report_theme", "aurex") if repo else "aurex") or "aurex"
    if key == "custom" and repo:
        p, g = repo.setting("report_primary", "#0B1F3A") or "#0B1F3A", repo.setting("report_accent", "#B8892B") or "#B8892B"
        try:
            th = dict(THEMES["royal"], ink=p, rule=g, band_bg=p, band_fg=_mix(g, "#FFFFFF", 0.35), head_bg=p, head_fg=_mix(g, "#FFFFFF", 0.55), zebra=_mix(p, "#FFFFFF", 0.96),
                      total=_mix(g, "#FFFFFF", 0.82), line=_mix(g, "#FFFFFF", 0.55), soft=_mix(p, "#FFFFFF", 0.96))
        except ValueError:
            th = dict(THEMES["royal"])
    elif key in ("aurex", "app"):
        th = app_theme()
    else:
        th = dict(THEMES.get(key, THEMES["aurex"]))
    th["font"] = (repo.setting("report_font", "Cairo") if repo else "Cairo") or "Cairo"
    try:
        th["size"] = int((repo.setting("report_size", "10") if repo else "10") or 10)
    except ValueError:
        th["size"] = 10
    th["footer"] = repo.setting("report_footer", "") if repo else ""
    th["logo"] = (repo.setting("report_logo", "1") if repo else "1") != "0"
    # 100.14.0: إضافات القسيمة والتقارير قابلة للتشغيل/الإيقاف والتعديل من «تصميم التقارير»
    g = (lambda k, d: (repo.setting(k, d) if repo else d) or d)
    th["qr"] = g("report_qr", "1") != "0"
    th["compare"] = g("report_compare", "1") != "0"
    th["infobox"] = g("report_infobox", "1") != "0"
    th["sigs"] = [x.strip() for x in g("report_sigs", DEFAULT_SIGS).split("،") if x.strip()]
    th["sigs_payroll"] = [x.strip() for x in g("report_sigs_payroll", DEFAULT_SIGS_PAYROLL).split("،") if x.strip()]
    th["slip_note"] = g("report_slip_note", DEFAULT_SLIP_NOTE)
    th["currency"] = g("currency_symbol", "₪")
    th["cur_name"], th["cur_sub"] = g("currency_name", "شيكل"), g("currency_sub", "أغورة")
    TH.clear(); TH.update(th)


DEFAULT_SIGS = "توقيع الموظف، المحاسب، الختم والاعتماد"
DEFAULT_SIGS_PAYROLL = "المحاسب، المدير المالي، المدير العام"
DEFAULT_SLIP_NOTE = "هذه القسيمة سرية وخاصة بالموظف"


_NUM = re.compile(r"\+?\d+(?:[-/:]\d+)+(?: \d{2}:\d{2})?")


def ltr(text):
    """يمنع انقلاب التواريخ وأرقام الهواتف داخل النص العربي (علامة اتجاه حول كل منها)."""
    return _NUM.sub("\u200e\\g<0>\u200e", text)


def esc(v):
    return ltr(_html.escape(str(v)))


def company():
    """بيانات الشركة المحفوظة + مسار الشعار."""
    from . import pages
    repo = pages._ACTIVE_REPO
    info = {k: (repo.setting("company_" + k, "") if repo else "") or "" for k in ("name", "address", "phone", "email", "tax_no")}
    try:
        from .sys_pages import company_logo_path
        info["logo"] = company_logo_path() or ""
    except Exception:
        info["logo"] = ""
    return info


def header(c, fallback_name=""):
    _refresh()
    name = c["name"] or fallback_name
    lines = [c["address"], "  |  ".join(x for x in (c["phone"], c["email"]) if x), "الرقم الضريبي / السجل: %s" % c["tax_no"] if c["tax_no"] else ""]
    text = "<span style='font-size:19pt;font-weight:700;color:%s'>%s</span>" % (TH["ink"], esc(name))
    text += "".join("<br><span style='font-size:8.5pt;color:%s'>%s</span>" % (TH["grey"], esc(x)) for x in lines if x)
    logo = "<img src='%s' height='64'>" % QUrl.fromLocalFile(c["logo"]).toString() if c["logo"] and TH["logo"] else ""
    return ("<table width='100%%' cellspacing='0' cellpadding='4'><tr><td width='65%%' align='right'>%s</td><td width='35%%' align='left'>%s</td></tr></table>"
            "<table width='100%%' cellspacing='0' cellpadding='0'><tr><td bgcolor='%s' style='font-size:3pt'>&nbsp;</td></tr></table>"
            "<table width='100%%' cellspacing='0' cellpadding='0'><tr><td bgcolor='%s' style='font-size:1pt'>&nbsp;</td></tr></table>") % (text, logo, TH["ink"], TH["rule"])


def band(title, sub=""):
    _refresh()
    return ("<br><table width='100%%' cellspacing='0' cellpadding='10'><tr><td bgcolor='%s' align='center'><span style='font-size:15pt;font-weight:700;color:%s'>%s</span>%s</td></tr></table><br>"
            % (TH["band_bg"], TH["band_fg"], esc(title), "<br><span style='font-size:9pt;color:%s'>%s</span>" % (TH["band_fg"], esc(sub)) if sub else ""))


def info(pairs, per_row=2):
    _refresh()
    """مربعات «العنوان: القيمة»."""
    out = "<table width='100%' cellspacing='2' cellpadding='5'>"
    for i in range(0, len(pairs), per_row):
        chunk = pairs[i:i + per_row]
        out += "<tr>" + "<td></td>" * (per_row - len(chunk))
        for k, v in reversed(chunk):
            out += "<td bgcolor='%s' align='right'><span style='color:%s;font-size:8.5pt'>%s</span><br><b>%s</b></td>" % (TH["soft"], TH["grey"], esc(k), esc(v if v != "" else "—"))
        out += "</tr>"
    return out + "</table><br>"


def table(headers, rows, total_last=False, pad=6, widths=None):
    """widths (100.41.0): نسب عرض الأعمدة % من إعدادات «التقارير» (اختياري)."""
    _refresh()
    out = "<table width='100%%' border='1' cellspacing='0' cellpadding='%d' style='border-color:%s;border-style:solid'><thead><tr>" % (pad, TH["line"])
    ws = list(widths) if widths and len(widths) == len(headers) else [None] * len(headers)
    out += "".join("<th bgcolor='%s' style='color:%s'%s>%s</th>" % (TH["head_bg"], TH["head_fg"], (" width='%g%%'" % w) if w else "", esc(h))
                   for h, w in reversed(list(zip(headers, ws)))) + "</tr></thead>"
    for i, r in enumerate(rows):
        total = total_last and i == len(rows) - 1
        bg = TH["total"] if total else (TH["zebra"] if i % 2 else "#FFFFFF")
        out += "<tr>" + "".join("<td bgcolor='%s' align='center'>%s</td>" % (bg, "<b>%s</b>" % esc(c) if total else esc(c)) for c in reversed(list(r))) + "</tr>"
    return out + "</table>"


def highlight(label, value):
    return ("<br><table width='100%%' cellspacing='0' cellpadding='9'><tr><td bgcolor='#ECFDF5' align='center'><span style='color:#047857;font-size:11pt'>%s</span>"
            "<br><span style='color:#065F46;font-size:20pt;font-weight:700'>%s</span></td></tr></table>") % (esc(label), esc(value))


def signatures(names):
    cells = "".join("<td align='center'><b>%s</b><br><br>..............................</td>" % esc(n) for n in reversed(names))
    return "<br><table width='100%%' cellpadding='6'><tr>%s</tr></table>" % cells


def header2(c, title, sub="", fallback_name=""):
    """رأس تصميم 10.11.0: شريط فاتح فيه شعار الشركة بشكله الأصلي (بلا دائرة) + اسمها وبياناتها، ومربع العنوان على اليسار،
    ثم خط أزرق. يُستعمل لكل التقارير والقسائم والكشوف."""
    _refresh()
    name = c["name"] or fallback_name or "AUREX HR PRO"
    l1 = " · ".join(x for x in (c["address"], c["phone"], c["email"]) if x)
    l2 = "الرقم الضريبي / السجل: %s" % c["tax_no"] if c["tax_no"] else ""
    text = "<span style='font-size:16pt;font-weight:800;color:%s'>%s</span>" % (TH["band_fg"], esc(name))
    text += "".join("<br><span style='font-size:8pt;color:%s'>%s</span>" % (TH["grey"], esc(x)) for x in (l1, l2) if x)
    logo = "<img src='%s' height='62'>" % QUrl.fromLocalFile(c["logo"]).toString() if c["logo"] and TH["logo"] else ""
    tbox = ("<table cellspacing='0' cellpadding='7' border='1' style='border-color:%s;border-style:solid'><tr><td bgcolor='#FFFFFF' align='center'>"
            "<span style='font-size:8.5pt;font-weight:700;color:%s'>%s</span>%s</td></tr></table>"
            % (TH["rule"], TH["rule"], esc(title), "<br><span style='font-size:12.5pt;font-weight:800;color:%s'>%s</span>" % (TH["ink"], esc(sub)) if sub else ""))
    return ("<table width='100%%' cellspacing='0' cellpadding='7' bgcolor='%s'><tr>"
            "<td width='30%%' align='left' valign='middle'>%s</td><td width='56%%' align='right' valign='middle'>%s</td>"
            "<td width='14%%' align='center' valign='middle'>%s</td></tr></table>"
            "<table width='100%%' cellspacing='0' cellpadding='0'><tr><td bgcolor='%s' style='font-size:2.5pt'>&nbsp;</td></tr></table><br>"
            % (TH["band_bg"], tbox, text, logo, TH["rule"]))


def footer2(note=""):
    stamp = ltr(datetime.now().strftime("%Y-%m-%d %H:%M"))
    txt = esc(TH["footer"]) if TH["footer"] else esc(note or "Osama Zidan IT & Communication Technology")
    return ("<br><table width='100%%' cellspacing='0' cellpadding='0'><tr><td bgcolor='%s' style='font-size:1pt'>&nbsp;</td></tr></table>"
            "<table width='100%%' cellpadding='5'><tr><td align='left'><span style='color:%s;font-size:7.5pt'>%s</span></td>"
            "<td align='right'><span style='color:%s;font-size:7.5pt'>صادر من AUREX HR PRO · %s</span></td></tr></table>" % (TH["rule"], TH["grey"], txt, TH["grey"], stamp))


def page(title, body, sub="", fallback_name="", note=""):
    _refresh()
    return ("<html dir='rtl'><body style='font-family:%s;font-size:%dpt;color:#1E293B'>%s%s%s</body></html>"
            % (TH["font"], TH["size"], header2(company(), title, sub, fallback_name), body, footer2(note)))


# ------------------------------------------------------------------ مكوّنات تصميم 10.11.0 (قسائم وكشوف)
TONES = {"blue": ("#1E3A8A", "#EEF4FF"), "red": ("#BE123C", "#FFF1F2"), "amber": ("#B45309", "#FFFBEB"), "green": ("#047857", "#ECFDF5"),
         "violet": ("#6D28D9", "#F5F3FF"), "teal": ("#0F766E", "#F0FDFA"), "grey": ("#475569", "#F1F5F9")}


def grid(pairs, cols=3):
    """بيانات الموظف في شبكة بإطار: (العنوان، القيمة)."""
    _refresh()
    out = "<table width='100%%' border='1' cellspacing='0' cellpadding='5' style='border-color:%s;border-style:solid'>" % TH["line"]
    for i in range(0, len(pairs), cols):
        out += "<tr>" + "".join("<td width='%d%%' align='right'><span style='color:%s;font-size:8pt'>%s</span><br><b style='font-size:10.5pt'>%s</b></td>"
                                % (100 // cols, TH["rule"], esc(k), esc(v if v not in ("", None) else "—")) for k, v in reversed(pairs[i:i + cols])) + "</tr>"
    return out + "</table><br>"


def strip(right, left=""):
    """سطر معلومات في إطار رفيع (اسم الموظف يميناً وتفاصيل يساراً)."""
    return ("<table width='100%%' border='1' cellspacing='0' cellpadding='7' style='border-color:%s;border-style:solid'><tr>"
            "<td align='left'><span style='color:%s;font-size:8.5pt'>%s</span></td><td align='right'>%s</td></tr></table><br>" % (TH["line"], TH["grey"], left, right))


def tiles(items):
    """بطاقات أرقام ملوّنة: [(القيمة، العنوان، اللون)] — اللون من TONES."""
    cells = ""
    for v, lbl, tone in reversed(items):
        fg, bg = (TH["band_fg"], TH["soft"]) if tone == "blue" else TONES.get(tone, TONES["blue"])
        cells += ("<td bgcolor='%s' align='center' width='%d%%'><span style='font-size:14pt;font-weight:800;color:%s'>%s</span><br>"
                  "<span style='font-size:8pt;color:#475569'>%s</span></td>" % (bg, 100 // max(1, len(items)), fg, esc(v), esc(lbl)))
    return "<table width='100%%' cellspacing='4' cellpadding='5'><tr>%s</tr></table>" % cells


def ledger(title, rows, total_label, total, tone="green", hi=None):
    """جدول بندين (البند، المبلغ) بعنوان وإجمالي؛ hi: اسم بند يُظلَّل (مثل بدل الغلاء)."""
    fg = TONES[tone][0]
    out = ("<table width='100%%' border='1' cellspacing='0' cellpadding='4' style='border-color:%s;border-style:solid'>"
           "<tr><td colspan='2' bgcolor='%s' align='right'><b style='color:%s'>%s</b></td></tr>" % (TH["line"], TH["head_bg"], TH["ink"], esc(title)))
    for k, v in rows:
        sp = hi and hi in k
        bg = "#FFFBEB" if sp else "#FFFFFF"; col = "#B45309" if sp else "#1E293B"
        out += "<tr><td bgcolor='%s' align='left' width='34%%' style='color:%s'><b>%s</b></td><td bgcolor='%s' align='right' style='color:%s'>%s%s%s</td></tr>" % (
            bg, col, esc(v), bg, col, "<b>" if sp else "", esc(k), "</b>" if sp else "")
    out += ("<tr><td bgcolor='%s' align='left'><b style='color:%s'>%s</b></td><td bgcolor='%s' align='right'><b>%s</b></td></tr></table>"
            % (TH["total"], fg, esc(total), TH["total"], esc(total_label)))
    return out


def side_by_side(right, left):
    return "<table width='100%%' cellspacing='0' cellpadding='0'><tr><td width='49%%' valign='top'>%s</td><td width='2%%'></td><td width='49%%' valign='top'>%s</td></tr></table><br>" % (left, right)


def net_box(label, amount, words="", cur="₪", note=""):
    """note: سطر HTML جاهز تحت التفقيط (مثل المقارنة بالشهر الماضي)."""
    return ("<table width='100%%' border='2' cellspacing='0' cellpadding='9' style='border-color:%s;border-style:solid'><tr>"
            "<td bgcolor='%s' align='left' width='40%%'><span style='font-size:22pt;font-weight:800;color:%s'>%s</span> <span style='color:%s'>%s</span></td>"
            "<td bgcolor='%s' align='right'><b style='color:%s;font-size:11pt'>%s</b>%s%s</td></tr></table><br>"
            % (TH["rule"], TH["soft"], TH["ink"], esc(amount), TH["band_fg"], esc(cur),
               TH["soft"], TH["band_fg"], esc(label), "<br><span style='font-size:8pt;color:#475569'>%s</span>" % esc(words) if words else "",
               "<br><span style='font-size:8pt'>%s</span>" % note if note else ""))


def sig_lines(names):
    cells = "".join("<td align='center' width='%d%%'><br><table width='88%%' cellspacing='0' cellpadding='0'><tr><td bgcolor='%s' style='font-size:1pt'>&nbsp;</td></tr></table>"
                    "<b style='font-size:9pt'>%s</b></td>" % (100 // max(1, len(names)), TH["rule"], esc(n)) for n in reversed(names))
    return "<table width='100%%' cellpadding='6'><tr>%s</tr></table>" % cells


PILL = {"present": ("#047857", "#DCFCE7"), "late": ("#B45309", "#FEF3C7"), "absent": ("#BE123C", "#FFE4E6"), "ot": ("#6D28D9", "#EDE9FE"),
        "leave": ("#0F766E", "#CCFBF1"), "off": ("#475569", "#F1F5F9"), "holiday": ("#3730A3", "#E0E7FF")}


def pill(text, kind):
    fg, bg = PILL.get(kind, PILL["off"])
    return "<span style='background-color:%s;color:%s;font-weight:700;font-size:8pt'>&nbsp;%s&nbsp;</span>" % (bg, fg, esc(text))


_ONES = ("", "واحد", "اثنان", "ثلاثة", "أربعة", "خمسة", "ستة", "سبعة", "ثمانية", "تسعة", "عشرة", "أحد عشر", "اثنا عشر", "ثلاثة عشر", "أربعة عشر",
         "خمسة عشر", "ستة عشر", "سبعة عشر", "ثمانية عشر", "تسعة عشر")
_TENS = ("", "", "عشرون", "ثلاثون", "أربعون", "خمسون", "ستون", "سبعون", "ثمانون", "تسعون")
_HUND = ("", "مئة", "مئتان", "ثلاثمئة", "أربعمئة", "خمسمئة", "ستمئة", "سبعمئة", "ثمانمئة", "تسعمئة")


def _under_1000(n):
    h, r = divmod(n, 100); parts = [_HUND[h]] if h else []
    if r < 20:
        if r:
            parts.append(_ONES[r])
    else:
        t, o = divmod(r, 10); parts.append(("%s و%s" % (_ONES[o], _TENS[t])) if o else _TENS[t])
    return " و".join(parts)


def words(amount, unit="شيكل", sub="أغورة"):
    """تفقيط عربي مبسّط: «فقط ألفان وثمانية وثلاثون شيكلاً و91 أغورة لا غير»."""
    try:
        amount = round(float(amount), 2)
    except (TypeError, ValueError):
        return ""
    if amount < 0:
        return ""
    n = int(amount); frac = int(round((amount - n) * 100))
    if n == 0:
        txt = "صفر"
    else:
        parts = []
        for size, one, two, many, sing in ((10 ** 6, "مليون", "مليونان", "ملايين", "مليون"), (1000, "ألف", "ألفان", "آلاف", "ألف")):
            k, n = divmod(n, size)
            if k == 1:
                parts.append(one)
            elif k == 2:
                parts.append(two)
            elif 3 <= k <= 10:
                parts.append("%s %s" % (_under_1000(k), many))
            elif k > 10:
                parts.append("%s %s" % (_under_1000(k), sing))
        if n:
            parts.append(_under_1000(n))
        txt = " و".join(parts)
    out = "فقط %s %s" % (txt, unit)
    if frac:
        out += " و%d %s" % (frac, sub)
    return out + " لا غير"


def document(html):
    d = QTextDocument(); d.setHtml(html); return d


def print_doc(doc, device):
    """100.12.0: يطبع المستند على مساحة الورقة كاملة (داخل هوامش 10 مم). قبل هيك كان Qt يضيف هامش 2 سم إضافي
    من كل جهة لأي مستند غير مقسّم لصفحات، فتضيق المساحة وتنزل التواقيع/التذييل لصفحة ثانية فاضية."""
    from PySide6.QtCore import QSizeF
    r = device.pageLayout().paintRect(QPageLayout.Millimeter)
    px = lambda mm: mm / 25.4 * 96.0
    doc.setPageSize(QSizeF(px(r.width()), px(r.height())))
    doc.print_(device)


def write(path, html, landscape=False):
    w = QPdfWriter(path); w.setPageSize(QPageSize(QPageSize.A4)); w.setPageMargins(QMarginsF(10, 10, 10, 10), QPageLayout.Millimeter)
    w.setPageOrientation(QPageLayout.Landscape if landscape else QPageLayout.Portrait)
    print_doc(document(html), w)


def letter(html):
    """خطاب hrx.letter_html برأس الشركة وشريط العنوان نفسيهما."""
    c = company()
    html = ltr(html).replace("<h2 align='center'>%s</h2>" % _html.escape(c["name"]), header(c), 1)
    return re.sub(r"<h1 align='center'>(.*?)</h1>", lambda m: band(_html.unescape(m.group(1))), html, count=1)
